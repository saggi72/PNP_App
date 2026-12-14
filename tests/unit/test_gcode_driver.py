"""Tests for the G-code motion driver using a loopback transport."""
from __future__ import annotations

import importlib.resources

import pytest
import yaml

from pnp_studio.config.schema import MachineConfig
from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.hal.gcode_driver import GcodeMotionDriver
from pnp_studio.transport.loopback import LoopbackTransport


def make_config(command_timeout_s: float = 5.0) -> MachineConfig:
    resource = importlib.resources.files("pnp_studio.config").joinpath("default_machine.yaml")
    cfg = MachineConfig.model_validate(yaml.safe_load(resource.read_text(encoding="utf-8")))
    return cfg.model_copy(
        update={"motion": cfg.motion.model_copy(update={"command_timeout_s": command_timeout_s})}
    )


def make_responder(sent: list[str]):
    def responder(line: str) -> list[str]:
        sent.append(line)
        if line == "M115":
            return ["FIRMWARE_NAME:MS-PNP 0.1", "ok"]
        if line == "M114":
            return ["X:1.000 Y:2.000 Z:-3.000 U:-4.000 A:5.000 B:6.000", "ok"]
        if line == "M105":
            return ["P1:-55.5", "ok"]
        return ["ok"]

    return responder


def make_driver(command_timeout_s: float = 5.0) -> tuple[GcodeMotionDriver, list[str]]:
    sent: list[str] = []
    transport = LoopbackTransport(make_responder(sent))
    return GcodeMotionDriver(transport, make_config(command_timeout_s)), sent


def test_connect_returns_firmware_info() -> None:
    driver, sent = make_driver()
    info = driver.connect()
    assert "FIRMWARE_NAME" in info
    assert sent[0] == "M115"


def test_move_builds_expected_command() -> None:
    driver, sent = make_driver()
    driver.connect()
    driver.move({"X": 10.0, "Z1": -1.5}, 50.0)
    assert sent[-1] == "G0 X10.000 Z-1.500 F3000"


def test_get_position_parses_m114() -> None:
    driver, _ = make_driver()
    driver.connect()
    position = driver.get_position()
    assert position["X"] == pytest.approx(1.0)
    assert position["Z1"] == pytest.approx(-3.0)
    assert position["Z2"] == pytest.approx(-4.0)
    assert position["B"] == pytest.approx(6.0)


def test_missing_ok_raises_e103() -> None:
    transport = LoopbackTransport(lambda line: [])
    driver = GcodeMotionDriver(transport, make_config(command_timeout_s=0.05))
    transport.open()
    with pytest.raises(PnpError) as excinfo:
        driver.move({"X": 1.0}, 10.0)
    assert excinfo.value.code is ErrorCode.COMMAND_TIMEOUT


def test_error_line_raises_e104() -> None:
    transport = LoopbackTransport(lambda line: ["error:Unknown command"])
    driver = GcodeMotionDriver(transport, make_config())
    transport.open()
    with pytest.raises(PnpError) as excinfo:
        driver.move({"X": 1.0}, 10.0)
    assert excinfo.value.code is ErrorCode.FIRMWARE_ERROR


def test_unknown_actuator_raises_e902() -> None:
    driver, _ = make_driver()
    driver.connect()
    with pytest.raises(PnpError) as excinfo:
        driver.set_actuator("nope", True)
    assert excinfo.value.code is ErrorCode.INTERNAL


def test_set_actuator_sends_template() -> None:
    driver, sent = make_driver()
    driver.connect()
    driver.set_actuator("n1_vac", True)
    assert sent[-1] == "M42 P11 S255"
    driver.set_actuator("n1_vac", False)
    assert sent[-1] == "M42 P11 S0"


def test_read_sensor_parses_value() -> None:
    driver, _ = make_driver()
    driver.connect()
    assert driver.read_sensor("n1_pressure") == pytest.approx(-55.5)


def test_home_sends_home_command() -> None:
    driver, sent = make_driver()
    driver.connect()
    driver.home()
    assert sent[-1] == "G28"
