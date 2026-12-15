"""Console distance modes (G90/G91), refused frame changes and resync after late replies."""
from __future__ import annotations

import pytest

from pnp_studio.config.profile import example_gcode_profile
from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.hal.gcode_driver import RESYNC_CMD, GcodeMotionDriver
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
    driver.home()
    return driver, firmware


@pytest.mark.parametrize("flavor", FLAVORS)
def test_relative_moves_are_checked_against_current_position(flavor: str) -> None:
    driver, firmware = make(flavor)
    x_max = driver._cfg.axis("X").soft_max_mm
    driver.send_raw("G0 X10")
    driver.send_raw("G91")
    driver.send_raw("G0 X5")
    assert firmware.position["X"] == pytest.approx(15.0)
    with pytest.raises(PnpError) as info:
        driver.send_raw(f"G0 X{x_max}")  # 15 + max is outside even though max alone is not
    assert info.value.code is ErrorCode.SOFT_LIMIT
    with pytest.raises(PnpError):
        driver.send_raw("G1 X-20")  # 15 - 20 < 0
    driver.send_raw("G90")
    driver.send_raw(f"G0 X{x_max}")  # absolute again: allowed


@pytest.mark.parametrize("flavor", FLAVORS)
def test_driver_move_restores_absolute_mode(flavor: str) -> None:
    driver, firmware = make(flavor)
    driver.send_raw("G91")
    assert firmware.relative
    driver.move({"X": 40.0}, 50.0)
    assert not firmware.relative
    assert firmware.position["X"] == pytest.approx(40.0)  # not 40 mm further


def test_modal_word_on_the_move_line() -> None:
    driver, _firmware = make("marlin")
    driver.send_raw("G0 X10")
    driver.send_raw("G91 G0 X2")  # mode switch and move in one line
    assert driver._relative
    with pytest.raises(PnpError):
        driver.send_raw("G90 G0 X-1")


@pytest.mark.parametrize("line", ["G92 X0", "g92.1", "N4 G92 Y5*12", "G20", "G0 G20 X1"])
def test_frame_changes_are_refused(line: str) -> None:
    driver, firmware = make("marlin")
    sent = len(firmware.received)
    with pytest.raises(PnpError):
        driver.send_raw(line)
    assert len(firmware.received) == sent


def test_home_after_relative_mode_then_absolute_move() -> None:
    driver, firmware = make("marlin")
    driver.send_raw("G91")
    driver.home()  # G28 works in either mode
    assert firmware.homed
    driver.move({"X": 3.0}, 50.0)
    assert firmware.position["X"] == pytest.approx(3.0)


def test_grbl_jog_uses_its_own_mode() -> None:
    driver, _firmware = make("grbl")
    with pytest.raises(PnpError):
        driver.send_raw("$J=G91 X-5 F600")  # from X=0: below the soft minimum
    assert not driver._relative  # $J modal words do not stick


@pytest.mark.parametrize("flavor", FLAVORS)
def test_late_reply_after_timeout_is_resynchronised(flavor: str) -> None:
    driver, firmware = make(flavor)
    firmware.late_next = True
    with pytest.raises(PnpError) as info:
        driver.move({"X": 7.0}, 50.0)  # its ok only arrives with the next command
    assert info.value.code is ErrorCode.COMMAND_TIMEOUT
    driver.set_actuator("n1_vac", True)  # resync first, then the real command
    assert RESYNC_CMD in firmware.received
    assert firmware.pins["9"] == 255
    # The late ok did not answer a later command: positions still line up.
    driver.move({"X": 9.0}, 50.0)
    assert driver.get_position()["X"] == pytest.approx(9.0)


def test_resync_failure_keeps_the_link_marked() -> None:
    driver, firmware = make("marlin")
    firmware.silent = True
    with pytest.raises(PnpError):
        driver.move({"X": 1.0}, 10.0)
    with pytest.raises(PnpError):
        driver.move({"X": 2.0}, 10.0)  # resync also times out
    assert driver._needs_sync
    firmware.silent = False
    driver.move({"X": 3.0}, 10.0)
    assert not driver._needs_sync
