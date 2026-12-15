"""Tests of SimLabMotionDriver: the machine page drives the SimLab world directly."""
from __future__ import annotations

import threading
import time

import pytest

from pnp_app.hal.simlab_driver import SimLabMotionDriver
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.core.errors import ErrorCode, PnpError


@pytest.fixture()
def driver(base_layout: Layout) -> SimLabMotionDriver:
    return SimLabMotionDriver(SimContext(base_layout))


def _tick(world: object, seconds: float = 5.0) -> None:
    """Advance the world clock until the move finishes."""
    world.clock.advance_by(seconds)  # type: ignore[attr-defined]
    world.update()  # type: ignore[attr-defined]


def test_connect_and_disconnect(driver: SimLabMotionDriver) -> None:
    assert not driver.is_connected()
    assert driver.connect() == "SimLab direct"
    assert driver.is_connected()
    driver.disconnect()
    assert not driver.is_connected()


def test_move_and_wait(driver: SimLabMotionDriver) -> None:
    driver.connect()
    driver.move({"X": 50.0, "Y": 25.0}, 300.0)
    assert driver.world.moving()
    _tick(driver.world)
    driver.wait_motion_done(1.0)
    position = driver.get_position()
    assert position["X"] == pytest.approx(50.0, abs=0.01)
    assert position["Y"] == pytest.approx(25.0, abs=0.01)


def test_soft_limit_raises_e202(driver: SimLabMotionDriver) -> None:
    driver.connect()
    with pytest.raises(PnpError) as excinfo:
        driver.move({"X": 999.0}, 300.0)
    assert excinfo.value.code is ErrorCode.SOFT_LIMIT


def test_unknown_axis_raises_e902(driver: SimLabMotionDriver) -> None:
    driver.connect()
    with pytest.raises(PnpError) as excinfo:
        driver.move({"Q": 1.0}, 300.0)
    assert excinfo.value.code is ErrorCode.INTERNAL


def test_home_sets_homed(driver: SimLabMotionDriver) -> None:
    driver.connect()
    driver.move({"X": 100.0}, 300.0)
    _tick(driver.world)
    driver.wait_motion_done(1.0)
    # home() blocks until the move finishes; tick the world meanwhile, the way
    # the SimLab run panel timer does in the real app.
    stop = threading.Event()

    def ticker() -> None:
        while not stop.is_set():
            driver.world.clock.advance_by(0.05)
            driver.world.update()
            time.sleep(0.005)

    thread = threading.Thread(target=ticker, daemon=True)
    thread.start()
    try:
        driver.home()
    finally:
        stop.set()
        thread.join(timeout=2.0)
    assert driver.world.homed
    # The world adds position noise on arrival (gantry.position_noise_sigma_mm).
    assert driver.get_position()["X"] == pytest.approx(0.0, abs=0.5)


def test_wait_motion_done_timeout_raises_e103(driver: SimLabMotionDriver) -> None:
    driver.connect()
    driver.move({"X": 400.0}, 1.0)
    with pytest.raises(PnpError) as excinfo:
        driver.wait_motion_done(0.05)
    assert excinfo.value.code is ErrorCode.COMMAND_TIMEOUT


def test_actuator_and_sensor(driver: SimLabMotionDriver) -> None:
    driver.connect()
    driver.set_actuator("n1_vac", True)
    assert driver.world.actuators["n1_vac"] is True
    value = driver.read_sensor("n1_pressure")
    assert isinstance(value, float)


def test_unknown_actuator_raises_e902(driver: SimLabMotionDriver) -> None:
    driver.connect()
    with pytest.raises(PnpError) as excinfo:
        driver.set_actuator("khong_co", True)
    assert excinfo.value.code is ErrorCode.INTERNAL


def test_emergency_stop_latches(driver: SimLabMotionDriver) -> None:
    driver.connect()
    driver.emergency_stop()
    assert driver.world.estop
    with pytest.raises(PnpError) as excinfo:
        driver.move({"X": 10.0}, 300.0)
    assert excinfo.value.code is ErrorCode.INVALID_STATE
