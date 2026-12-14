"""Tests for the machine controller."""
from __future__ import annotations

import importlib.resources
import time
from collections.abc import Iterator
from typing import Any

import pytest
import yaml

from pnp_studio.config.schema import MachineConfig
from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.core.events import TOPIC_MACHINE_IO, EventBus
from pnp_studio.core.state_machine import MachineState
from pnp_studio.hal.sim_driver import SimMotionDriver
from pnp_studio.services.machine_controller import MachineController


def make_config(
    speedup: float = 1000.0, watchdog_s: float = 10.0, **motion_overrides: Any
) -> MachineConfig:
    resource = importlib.resources.files("pnp_studio.config").joinpath("default_machine.yaml")
    cfg = MachineConfig.model_validate(yaml.safe_load(resource.read_text(encoding="utf-8")))
    motion_update = {"watchdog_s": watchdog_s, **motion_overrides}
    return cfg.model_copy(
        update={
            "sim": cfg.sim.model_copy(update={"speedup": speedup}),
            "motion": cfg.motion.model_copy(update=motion_update),
        }
    )


class RecordingDriver:
    """Small fake driver that records the order of commands."""

    def __init__(self, cfg: MachineConfig) -> None:
        self.cfg = cfg
        self.calls: list[tuple[str, Any]] = []
        self.connected = False
        self.position = {axis.name: 0.0 for axis in cfg.axes}

    def connect(self) -> str:
        self.connected = True
        return "fake"

    def disconnect(self) -> None:
        self.connected = False

    def is_connected(self) -> bool:
        return self.connected

    def home(self) -> None:
        self.calls.append(("home", None))
        for axis in self.cfg.axes:
            self.position[axis.name] = axis.home_mm

    def move(self, targets: dict[str, float], feedrate_mm_s: float) -> None:
        self.calls.append(("move", dict(targets)))
        self.position.update(targets)

    def wait_motion_done(self, timeout_s: float) -> None:
        self.calls.append(("wait", None))

    def get_position(self) -> dict[str, float]:
        return dict(self.position)

    def set_actuator(self, name: str, on: bool) -> None:
        self.calls.append(("actuator", (name, on)))

    def read_sensor(self, name: str) -> float:
        return 0.0

    def emergency_stop(self) -> None:
        self.calls.append(("estop", None))


class SlowDriver(RecordingDriver):
    """Fake driver whose home() is slower than the watchdog."""

    def home(self) -> None:
        time.sleep(0.5)
        super().home()


def start_controller(driver: Any, cfg: MachineConfig, bus: EventBus) -> MachineController:
    controller = MachineController(driver, cfg, bus)
    controller.start()
    return controller


@pytest.fixture()
def controller() -> Iterator[MachineController]:
    cfg = make_config()
    ctrl = start_controller(SimMotionDriver(cfg), cfg, EventBus())
    yield ctrl
    ctrl.stop()


def test_jog_before_home_raises_e201(controller: MachineController) -> None:
    controller.connect().result(timeout=5)
    with pytest.raises(PnpError) as excinfo:
        controller.jog("X", 1.0).result(timeout=5)
    assert excinfo.value.code is ErrorCode.NOT_HOMED


def test_sim_driver_jog_moves_position(controller: MachineController) -> None:
    controller.connect().result(timeout=5)
    controller.home().result(timeout=5)
    controller.jog("X", 1.0).result(timeout=5)
    assert controller.state is MachineState.IDLE


def test_move_to_raises_z_before_xy() -> None:
    cfg = make_config()
    driver = RecordingDriver(cfg)
    ctrl = start_controller(driver, cfg, EventBus())
    try:
        ctrl.connect().result(timeout=5)
        ctrl.home().result(timeout=5)
        ctrl.move_to({"X": 10.0, "Y": 5.0}).result(timeout=5)
        moves = [call for call in driver.calls if call[0] == "move"]
        assert moves[0][1] == {"Z1": -2.0, "Z2": -2.0}
        assert moves[1][1] == {"X": 10.0, "Y": 5.0}
    finally:
        ctrl.stop()


def test_error_turns_off_outputs_and_sets_error() -> None:
    cfg = make_config()
    driver = RecordingDriver(cfg)
    bus = EventBus()
    errors: list[dict[str, Any]] = []
    bus.subscribe("machine.error", errors.append)
    ctrl = start_controller(driver, cfg, bus)
    try:
        ctrl.connect().result(timeout=5)
        ctrl.home().result(timeout=5)
        ctrl.set_actuator("pump", True).result(timeout=5)
        with pytest.raises(PnpError):
            ctrl.jog("X", 1000.0).result(timeout=5)
        assert ctrl.state is MachineState.ERROR
        assert errors and errors[0]["code"] == "E202"
        off_names = {
            call[1][0] for call in driver.calls if call[0] == "actuator" and call[1][1] is False
        }
        assert "pump" in off_names
        assert "n1_vac" in off_names
    finally:
        ctrl.stop()


def test_watchdog_raises_e102() -> None:
    cfg = make_config(watchdog_s=0.1)
    driver = SlowDriver(cfg)
    ctrl = start_controller(driver, cfg, EventBus())
    try:
        ctrl.connect().result(timeout=5)
        with pytest.raises(PnpError) as excinfo:
            ctrl.home().result(timeout=5)
        assert excinfo.value.code is ErrorCode.CONNECTION_LOST
        assert ctrl.state is MachineState.ERROR
    finally:
        ctrl.stop()


def test_estop_sets_estop_and_cancels_pending() -> None:
    cfg = make_config()
    driver = SlowDriver(cfg)
    ctrl = start_controller(driver, cfg, EventBus())
    try:
        ctrl.connect().result(timeout=5)
        ctrl.home()
        time.sleep(0.05)
        queued = [ctrl.jog("X", 1.0) for _ in range(3)]
        ctrl.estop()
        assert ctrl.state is MachineState.ESTOP
        assert all(future.cancelled() for future in queued)
    finally:
        ctrl.stop()


def test_reset_after_estop_returns_to_connected() -> None:
    cfg = make_config()
    driver = RecordingDriver(cfg)
    ctrl = start_controller(driver, cfg, EventBus())
    try:
        ctrl.connect().result(timeout=5)
        ctrl.estop()
        assert ctrl.state is MachineState.ESTOP
        ctrl.reset()
        assert ctrl.state is MachineState.CONNECTED
    finally:
        ctrl.stop()


def test_state_events_published() -> None:
    cfg = make_config()
    driver = RecordingDriver(cfg)
    bus = EventBus()
    states: list[str] = []
    bus.subscribe("machine.state", lambda payload: states.append(payload["state"]))
    ctrl = start_controller(driver, cfg, bus)
    try:
        ctrl.connect().result(timeout=5)
        ctrl.home().result(timeout=5)
        assert states == ["CONNECTED", "HOMING", "IDLE"]
    finally:
        ctrl.stop()


def test_position_published_after_move() -> None:
    cfg = make_config()
    driver = RecordingDriver(cfg)
    bus = EventBus()
    positions: list[dict[str, float]] = []
    bus.subscribe("machine.position", lambda payload: positions.append(payload["position"]))
    ctrl = start_controller(driver, cfg, bus)
    try:
        ctrl.connect().result(timeout=5)
        ctrl.home().result(timeout=5)
        ctrl.jog("X", 1.0).result(timeout=5)
        assert positions[-1]["X"] == pytest.approx(1.0)
    finally:
        ctrl.stop()


def test_actuator_publishes_io_event() -> None:
    cfg = make_config()
    driver = RecordingDriver(cfg)
    bus = EventBus()
    ios: list[dict[str, Any]] = []
    bus.subscribe("machine.io", ios.append)
    ctrl = start_controller(driver, cfg, bus)
    try:
        ctrl.connect().result(timeout=5)
        ctrl.set_actuator("n1_vac", True).result(timeout=5)
        assert ios[-1] == {"name": "n1_vac", "on": True}
    finally:
        ctrl.stop()


def test_simulation_controls_exposed_for_sim_driver() -> None:
    cfg = make_config()
    ctrl = MachineController(SimMotionDriver(cfg), cfg, EventBus())
    try:
        assert ctrl.simulation is not None
    finally:
        ctrl.stop()


def test_simulation_controls_absent_for_plain_driver() -> None:
    cfg = make_config()
    ctrl = MachineController(RecordingDriver(cfg), cfg, EventBus())
    try:
        assert ctrl.simulation is None
    finally:
        ctrl.stop()


def test_home_failure_sets_error_state() -> None:
    cfg = make_config()
    driver = SimMotionDriver(cfg)
    ctrl = start_controller(driver, cfg, EventBus())
    try:
        ctrl.connect().result(timeout=5)
        driver.inject_home_failure()
        with pytest.raises(PnpError) as excinfo:
            ctrl.home().result(timeout=5)
        assert excinfo.value.code is ErrorCode.HOMING_FAILED
        assert ctrl.state is MachineState.ERROR
    finally:
        ctrl.stop()


def test_read_sensor_allowed_in_error_state() -> None:
    cfg = make_config()
    driver = RecordingDriver(cfg)
    ctrl = start_controller(driver, cfg, EventBus())
    try:
        ctrl.connect().result(timeout=5)
        ctrl.estop()
        assert ctrl.read_sensor("n1_pressure").result(timeout=5) == pytest.approx(0.0)
    finally:
        ctrl.stop()


class FlakyDriver(RecordingDriver):
    """Fake driver whose connect() fails a number of times before succeeding."""

    def __init__(self, cfg: MachineConfig, failures: int) -> None:
        super().__init__(cfg)
        self.failures = failures
        self.connect_calls = 0

    def connect(self) -> str:
        self.connect_calls += 1
        if self.connect_calls <= self.failures:
            raise PnpError(ErrorCode.CONNECT_FAILED, "flaky link")
        return super().connect()


def wait_for_state(ctrl: MachineController, state: MachineState, timeout_s: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if ctrl.state is state:
            return True
        time.sleep(0.01)
    return ctrl.state is state


def test_auto_reconnect_after_connection_lost() -> None:
    cfg = make_config(reconnect_interval_s=0.05)
    driver = SimMotionDriver(cfg)
    bus = EventBus()
    events: list[dict[str, Any]] = []
    bus.subscribe(TOPIC_MACHINE_IO, lambda payload: events.append(dict(payload)))
    ctrl = start_controller(driver, cfg, bus)
    try:
        ctrl.connect().result(timeout=5)
        driver.inject_disconnect()
        with pytest.raises(PnpError) as excinfo:
            ctrl.home().result(timeout=5)
        assert excinfo.value.code is ErrorCode.CONNECTION_LOST
        assert ctrl.state is MachineState.ERROR
        assert wait_for_state(ctrl, MachineState.CONNECTED)
        assert any(event.get("event") == "reconnected" for event in events)
        assert any(event.get("event") == "reconnect_scheduled" for event in events)
    finally:
        ctrl.stop()


def test_auto_reconnect_retries_until_success() -> None:
    cfg = make_config(reconnect_interval_s=0.05)
    driver = FlakyDriver(cfg, failures=2)
    ctrl = start_controller(driver, cfg, EventBus())
    try:
        with pytest.raises(PnpError) as excinfo:
            ctrl.connect().result(timeout=5)
        assert excinfo.value.code is ErrorCode.CONNECT_FAILED
        assert ctrl.state is MachineState.ERROR
        assert wait_for_state(ctrl, MachineState.CONNECTED)
        assert driver.connect_calls == 3
    finally:
        ctrl.stop()


def test_auto_reconnect_disabled_keeps_error() -> None:
    cfg = make_config(reconnect_interval_s=0.05, auto_reconnect=False)
    driver = FlakyDriver(cfg, failures=1)
    ctrl = start_controller(driver, cfg, EventBus())
    try:
        with pytest.raises(PnpError):
            ctrl.connect().result(timeout=5)
        time.sleep(0.2)
        assert ctrl.state is MachineState.ERROR
        assert driver.connect_calls == 1
    finally:
        ctrl.stop()


def test_stop_cancels_pending_reconnect() -> None:
    cfg = make_config(reconnect_interval_s=0.2)
    driver = FlakyDriver(cfg, failures=1)
    ctrl = start_controller(driver, cfg, EventBus())
    with pytest.raises(PnpError):
        ctrl.connect().result(timeout=5)
    assert ctrl.state is MachineState.ERROR
    ctrl.stop()
    time.sleep(0.4)
    assert driver.connect_calls == 1


def test_estop_cancels_pending_reconnect() -> None:
    cfg = make_config(reconnect_interval_s=0.2)
    driver = FlakyDriver(cfg, failures=1)
    ctrl = start_controller(driver, cfg, EventBus())
    try:
        with pytest.raises(PnpError):
            ctrl.connect().result(timeout=5)
        ctrl.estop()
        assert ctrl.state is MachineState.ESTOP
        time.sleep(0.4)
        assert driver.connect_calls == 1
    finally:
        ctrl.stop()
