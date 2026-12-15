"""Safety for real G-code machines: limits, first connection, blocked commands, lost link."""
from __future__ import annotations

import math
from concurrent.futures import Future
from typing import Any

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.machine_tools import MachineTools, command_word, is_blocked, is_dangerous
from pnp_app.run_options import RunOptions
from pnp_app.ui.job_page import JobRunner
from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.config.profile import example_gcode_profile
from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.hal.gcode_driver import GcodeMotionDriver
from pnp_studio.testing.fake_firmware import FakeFirmware
from pnp_studio.transport.loopback import LoopbackTransport

FLAVORS = ("marlin", "duet", "grbl")


def make(flavor: str) -> tuple[GcodeMotionDriver, FakeFirmware]:
    profile = example_gcode_profile(flavor=flavor)  # type: ignore[arg-type]
    profile.serial.command_timeout_s = 0.3
    cfg = profile.to_machine_config()
    firmware = FakeFirmware(flavor, "".join(axis.gcode_letter for axis in cfg.axes))
    driver = GcodeMotionDriver(LoopbackTransport(firmware), cfg, flavor)
    driver.connect()
    return driver, firmware


@pytest.mark.parametrize("flavor", FLAVORS)
@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, 1e9, -1e9])
def test_driver_refuses_bad_targets(flavor: str, value: float) -> None:
    driver, firmware = make(flavor)
    sent = len(firmware.received)
    with pytest.raises(PnpError) as info:
        driver.move({"X": value}, 100.0)
    assert info.value.code is ErrorCode.SOFT_LIMIT
    assert len(firmware.received) == sent  # nothing reached the machine


@pytest.mark.parametrize("flavor", FLAVORS)
def test_driver_clamps_feedrate_and_rejects_bad_feed(flavor: str) -> None:
    driver, firmware = make(flavor)
    driver.move({"X": 5.0}, 1e6)
    line = next(item for item in reversed(firmware.received) if "X5.000" in item)
    max_feed = driver._cfg.axis("X").max_feedrate_mm_s * 60
    assert line.endswith(f"F{max_feed:.0f}")
    with pytest.raises(PnpError):
        driver.move({"X": 5.0}, math.nan)


@pytest.mark.parametrize("flavor", FLAVORS)
def test_console_move_is_checked(flavor: str) -> None:
    driver, _firmware = make(flavor)
    with pytest.raises(PnpError):
        driver.send_raw("G0 X99999")
    with pytest.raises(PnpError):
        driver.send_raw("N5 G1 Ynan")
    driver.send_raw("G1 X10 F600")


@pytest.mark.parametrize("flavor", FLAVORS)
def test_error_and_timeout_are_reported(flavor: str) -> None:
    driver, firmware = make(flavor)
    firmware.fail_next = "error:20" if flavor == "grbl" else "Error:Printer halted. kill() called!"
    with pytest.raises(PnpError):
        driver.move({"X": 1.0}, 10.0)
    firmware.silent = True  # line lost / firmware hung
    with pytest.raises(PnpError) as info:
        driver.move({"X": 2.0}, 10.0)
    assert info.value.code is ErrorCode.COMMAND_TIMEOUT


def test_dangerous_and_blocked_commands() -> None:
    for line in ("M112", "M500", "M502", "M999", "$RST=*", "G92 X0", "M104 S200", "M109 S0",
                 "M140 S60", "$100=80", "n3 g0 x1"):
        assert is_dangerous(line), line
    assert not is_dangerous("M114")
    assert command_word("N10 g01 x1") == "G1"
    assert command_word("$RST=*") == "$RST"
    tools = MachineTools({}, {})
    assert is_blocked("M500", tools.blocked)
    assert is_blocked("$RST=$", tools.blocked)
    assert not is_blocked("M114", tools.blocked)


class LostController:
    """Controller whose link drops on the first move."""

    def __init__(self) -> None:
        self.outputs: list[tuple[str, bool]] = []
        self.state = type("S", (), {"value": "IDLE"})()

    def _future(self, exc: Exception | None = None) -> Future[Any]:
        future: Future[Any] = Future()
        if exc is None:
            future.set_result(None)
        else:
            future.set_exception(exc)
        return future

    def move_to(self, targets: dict[str, float], speed_factor: float = 1.0) -> Future[Any]:
        self.state.value = "DISCONNECTED"
        return self._future(PnpError(ErrorCode.COMMAND_TIMEOUT, "link lost"))

    def set_actuator(self, name: str, on: bool) -> Future[Any]:
        self.outputs.append((name, on))
        return self._future()


def test_lost_link_stops_job_without_waiting(qtbot: QtBot, base_layout: Layout) -> None:
    controller = LostController()
    runner = JobRunner(controller, SimContext(base_layout), layout_to_config(base_layout))  # type: ignore[arg-type]
    runner.ask_on_error = True  # would normally wait for retry/skip
    runner.options = RunOptions()
    results: list[tuple[bool, str]] = []
    runner.finished.connect(lambda ok, message: results.append((ok, message)))
    runner.start([{"part_code": "R1", "feeder_id": "f1", "package": "0603", "feeder_x": 1.0,
                   "feeder_y": 1.0, "target_x": 2.0, "target_y": 2.0}])
    qtbot.waitUntil(lambda: bool(results), timeout=5000)
    ok, message = results[0]
    assert not ok and "mất kết nối" in message
    vacuum = runner.cfg.nozzles[0].vacuum_actuator
    assert (vacuum, False) in controller.outputs


def test_first_real_connection_limits_speed(qtbot: QtBot, base_layout: Layout) -> None:
    from pnp_app.ui.safety import Role, engineer_pin
    from pnp_app.ui.unified_window import REAL_MACHINE_SPEED_LIMIT, UnifiedWindow

    window = UnifiedWindow(base_layout)
    qtbot.addWidget(window)
    try:
        assert window._real_machine_guard()  # SimLab: no question asked
        assert window.controller.speed_limit == 1.0
        window.profile = example_gcode_profile("Máy A")
        answers = [False, True]
        window._confirm = lambda *_a: answers.pop(0)  # type: ignore[method-assign]
        refused = window.controller.connect()
        assert isinstance(refused.exception(), PnpError)
        assert window._real_machine_guard()
        assert window.controller.speed_limit == REAL_MACHINE_SPEED_LIMIT
        assert window.job_runner.options.dry_run and window.run_page.check_dry.isChecked()
        assert window._real_machine_guard()  # asked once per profile and session
        assert not window.lift_speed_limit()  # operator cannot lift it
        window._confirm = lambda *_a: True  # type: ignore[method-assign]
        assert window.access.unlock(engineer_pin())
        assert window.access.role is Role.ENGINEER
        assert window.lift_speed_limit()
        assert window.controller.speed_limit == 1.0
    finally:
        window.close()


def test_broken_console_listener_does_not_break_commands() -> None:
    driver, _firmware = make("marlin")

    def broken(_direction: str, _line: str) -> None:
        raise RuntimeError("wrapped C/C++ object has been deleted")

    driver.listeners.append(broken)
    driver.move({"X": 3.0}, 50.0)  # must not raise
    assert broken not in driver.listeners
