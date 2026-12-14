"""Tests for the simulated motion driver."""
from __future__ import annotations

import importlib.resources
import time

import pytest
import yaml

from pnp_studio.config.schema import MachineConfig
from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.hal.sim_driver import SimMotionDriver


def make_config(speedup: float = 1000.0, vacuum_ramp_s: float = 0.0) -> MachineConfig:
    resource = importlib.resources.files("pnp_studio.config").joinpath("default_machine.yaml")
    cfg = MachineConfig.model_validate(yaml.safe_load(resource.read_text(encoding="utf-8")))
    sim = cfg.sim.model_copy(update={"speedup": speedup, "vacuum_ramp_s": vacuum_ramp_s})
    return cfg.model_copy(update={"sim": sim})


def connected_driver(speedup: float = 1000.0, vacuum_ramp_s: float = 0.0) -> SimMotionDriver:
    driver = SimMotionDriver(make_config(speedup, vacuum_ramp_s))
    driver.connect()
    return driver


def test_move_outside_soft_limit_raises_e202() -> None:
    driver = connected_driver()
    with pytest.raises(PnpError) as excinfo:
        driver.move({"X": 500.0}, 100.0)
    assert excinfo.value.code is ErrorCode.SOFT_LIMIT


def test_pressure_follows_vacuum_valve() -> None:
    driver = connected_driver()
    assert driver.read_sensor("n1_pressure") == pytest.approx(0.0)
    driver.set_actuator("n1_vac", True)
    assert driver.read_sensor("n1_pressure") == pytest.approx(-60.0)
    driver.set_actuator("n1_vac", False)
    assert driver.read_sensor("n1_pressure") == pytest.approx(0.0)


def test_pressure_ramps_gradually() -> None:
    driver = connected_driver(speedup=1.0, vacuum_ramp_s=0.2)
    driver.set_actuator("n1_vac", True)
    first = driver.read_sensor("n1_pressure")
    assert -60.0 < first <= 0.0
    time.sleep(0.25)
    assert driver.read_sensor("n1_pressure") == pytest.approx(-60.0)


def test_inject_disconnect_raises_e102() -> None:
    driver = connected_driver()
    driver.inject_disconnect()
    with pytest.raises(PnpError) as excinfo:
        driver.move({"X": 1.0}, 100.0)
    assert excinfo.value.code is ErrorCode.CONNECTION_LOST


def test_inject_timeout_raises_e103() -> None:
    driver = connected_driver()
    driver.inject_timeout()
    with pytest.raises(PnpError) as excinfo:
        driver.get_position()
    assert excinfo.value.code is ErrorCode.COMMAND_TIMEOUT


def test_inject_home_failure_raises_e203() -> None:
    driver = connected_driver()
    driver.inject_home_failure()
    with pytest.raises(PnpError) as excinfo:
        driver.home()
    assert excinfo.value.code is ErrorCode.HOMING_FAILED
    driver.home()


def test_inject_vacuum_failure_raises_e301() -> None:
    driver = connected_driver()
    driver.inject_vacuum_failure()
    driver.set_actuator("n1_vac", True)
    with pytest.raises(PnpError) as excinfo:
        driver.read_sensor("n1_pressure")
    assert excinfo.value.code is ErrorCode.VACUUM_NOT_REACHED


def test_get_position_after_move_and_wait() -> None:
    driver = connected_driver()
    driver.move({"X": 10.0, "Z1": -1.5}, 100.0)
    driver.wait_motion_done(5.0)
    position = driver.get_position()
    assert position["X"] == pytest.approx(10.0)
    assert position["Z1"] == pytest.approx(-1.5)


def test_estop_freezes_position_mid_move() -> None:
    driver = connected_driver(speedup=1.0)
    driver.move({"X": 100.0}, 100.0)
    time.sleep(0.1)
    driver.emergency_stop()
    frozen = driver.get_position()["X"]
    assert 0.0 < frozen < 100.0
    driver.wait_motion_done(1.0)
    assert driver.get_position()["X"] == pytest.approx(frozen)


def test_set_speedup_shortens_motion() -> None:
    driver = connected_driver(speedup=1.0)
    driver.set_speedup(1000.0)
    driver.move({"X": 100.0}, 100.0)
    started = time.monotonic()
    driver.wait_motion_done(5.0)
    assert time.monotonic() - started < 0.5


def test_home_moves_axes_to_home_position() -> None:
    driver = connected_driver()
    driver.move({"X": 10.0}, 100.0)
    driver.wait_motion_done(5.0)
    driver.home()
    assert driver.get_position()["X"] == pytest.approx(0.0)


def test_unknown_actuator_raises_e902() -> None:
    driver = connected_driver()
    with pytest.raises(PnpError) as excinfo:
        driver.set_actuator("nope", True)
    assert excinfo.value.code is ErrorCode.INTERNAL
