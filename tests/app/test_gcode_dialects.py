"""G-code driver against fake Marlin, Duet and GRBL firmware over LoopbackTransport."""
from __future__ import annotations

import pytest

from pnp_studio.config.profile import example_gcode_profile
from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.hal.gcode_driver import GcodeMotionDriver, _error_code
from pnp_studio.testing.fake_firmware import FakeFirmware
from pnp_studio.transport.loopback import LoopbackTransport
from pnp_studio.transport.ports import PortInfo, list_serial_ports

FLAVORS = ("marlin", "duet", "grbl")


def make(flavor: str, line_numbers: bool = False) -> tuple[GcodeMotionDriver, FakeFirmware]:
    profile = example_gcode_profile(flavor=flavor)  # type: ignore[arg-type]
    profile.serial.command_timeout_s = 0.3
    cfg = profile.to_machine_config()
    firmware = FakeFirmware(flavor, "".join(axis.gcode_letter for axis in cfg.axes))
    driver = GcodeMotionDriver(LoopbackTransport(firmware), cfg, flavor, line_numbers)
    return driver, firmware


@pytest.mark.parametrize("flavor", FLAVORS)
def test_connect_home_move_and_position(flavor: str) -> None:
    driver, firmware = make(flavor)
    assert "FIRMWARE_NAME" in driver.connect()
    driver.home()
    assert firmware.homed
    driver.move({"X": 12.5, "Y": 30.0}, 100.0)
    driver.wait_motion_done(1.0)
    position = driver.get_position()
    assert position["X"] == pytest.approx(12.5)
    assert position["Y"] == pytest.approx(30.0)
    home_cmd = {"marlin": "G28", "duet": "G28", "grbl": "$H"}[flavor]
    assert home_cmd in firmware.received


@pytest.mark.parametrize("flavor", FLAVORS)
def test_outputs_and_estop(flavor: str) -> None:
    driver, firmware = make(flavor)
    driver.connect()
    driver.set_actuator("n1_vac", True)
    assert firmware.pins["9"] == 255
    driver.set_actuator("n1_vac", False)
    assert firmware.pins["9"] == 0
    driver.emergency_stop()
    assert firmware.estopped
    assert firmware.received[-1] == ("\x18" if flavor == "grbl" else "M112")


@pytest.mark.parametrize("flavor", ("marlin", "duet"))
def test_sensor_value_on_the_ok_line(flavor: str) -> None:
    driver, _firmware = make(flavor)
    driver.connect()
    assert driver.read_sensor("n1_pressure") == pytest.approx(-55.0)
    assert driver.read_sensor("n2_pressure") == pytest.approx(-54.0)


def test_busy_lines_keep_the_command_alive() -> None:
    driver, firmware = make("marlin")
    driver.connect()
    firmware.busy_before_ok = 5
    driver.wait_motion_done(0.3)  # five busy lines then ok: no timeout


def test_firmware_error_is_mapped() -> None:
    driver, firmware = make("marlin")
    driver.connect()
    firmware.fail_next = "Error:Printer halted. kill() called!"
    with pytest.raises(PnpError) as info:
        driver.move({"X": 1.0}, 10.0)
    assert info.value.code is ErrorCode.FIRMWARE_ERROR


def test_grbl_alarm_during_home_is_homing_failed() -> None:
    driver, firmware = make("grbl")
    driver.connect()
    firmware.fail_next = "ALARM:9"
    with pytest.raises(PnpError) as info:
        driver.home()
    assert info.value.code is ErrorCode.HOMING_FAILED


def test_error_code_mapping() -> None:
    assert _error_code("ALARM:1") is ErrorCode.SOFT_LIMIT
    assert _error_code("Error: Home axes first") is ErrorCode.NOT_HOMED
    assert _error_code("error:20") is ErrorCode.FIRMWARE_ERROR


def test_timeout_when_firmware_is_silent() -> None:
    driver, firmware = make("duet")
    driver.connect()
    firmware.silent = True
    with pytest.raises(PnpError) as info:
        driver.get_position()
    assert info.value.code is ErrorCode.COMMAND_TIMEOUT


def test_line_numbers_and_checksums() -> None:
    driver, firmware = make("marlin", line_numbers=True)
    driver.connect()
    driver.home()
    assert firmware.received[0] == "M110 N0"
    assert firmware.received[1].startswith("N1 M115*")
    assert firmware.received[2].startswith("N2 G28*")
    assert firmware.homed


def test_grbl_never_uses_line_numbers() -> None:
    driver, firmware = make("grbl", line_numbers=True)
    driver.connect()
    assert firmware.received[0] == "$I"


def test_reconnect_after_lost_link() -> None:
    driver, _firmware = make("marlin")
    driver.connect()
    transport = driver._transport
    assert isinstance(transport, LoopbackTransport)
    transport.disconnect()
    with pytest.raises(PnpError) as info:
        driver.get_position()
    assert info.value.code is ErrorCode.CONNECTION_LOST
    driver.reconnect()
    assert "X" in driver.get_position()


def test_console_listener_sees_both_directions() -> None:
    driver, _firmware = make("marlin")
    seen: list[tuple[str, str]] = []
    driver.listeners.append(lambda direction, line: seen.append((direction, line)))
    driver.connect()
    assert driver.send_raw("M114")[0].startswith("X:")
    assert (">", "M114") in seen
    assert any(direction == "<" and line == "ok" for direction, line in seen)


def test_list_serial_ports_returns_port_infos() -> None:
    ports = list_serial_ports()
    assert all(isinstance(port, PortInfo) for port in ports)
    assert PortInfo("COM9", "USB").label() == "COM9 — USB"


def test_build_machine_passes_flavor_and_line_numbers(base_layout: object) -> None:
    from pnp_app.machine_setup import build_machine
    from pnp_simlab.servers.line_server import SimContext

    profile = example_gcode_profile(flavor="duet")
    profile.serial.line_numbers = True
    driver, _cfg = build_machine(profile, SimContext(base_layout))  # type: ignore[arg-type]
    assert isinstance(driver, GcodeMotionDriver)
    assert driver.flavor == "duet"
    assert driver._line_numbers
