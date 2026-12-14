"""Tests for the g-code firmware emulator."""
from __future__ import annotations

import re

import pytest

from pnp_simlab.emulators.gcode_firmware import GcodeFirmware
from pnp_simlab.engine.world import World
from pnp_simlab.model.layout import Layout


def make_firmware(layout: Layout) -> tuple[World, GcodeFirmware]:
    world = World(layout)
    return world, GcodeFirmware(world)


def run_until_idle(world: World, firmware: GcodeFirmware, reply_lines: list[str]) -> None:
    world.clock.advance_by(30.0)
    world.update()


def test_g0_before_home_is_refused(base_layout: Layout) -> None:
    _world, firmware = make_firmware(base_layout)
    reply = firmware.handle_line("G0 X10")
    assert reply.lines == ["error: not homed"]


def test_g28_homes_and_waits(base_layout: Layout) -> None:
    world, firmware = make_firmware(base_layout)
    reply = firmware.handle_line("G28")
    assert reply.lines == ["ok"]
    assert reply.wait_motion
    world.clock.advance_by(30.0)
    world.update()
    assert world.homed
    assert not world.moving()


def test_g28_with_axes(base_layout: Layout) -> None:
    world, firmware = make_firmware(base_layout)
    world.axes["X"] = 100.0
    world.axes["Y"] = 100.0
    reply = firmware.handle_line("G28 X")
    assert reply.lines == ["ok"]
    world.clock.advance_by(30.0)
    world.update()
    assert world.axes["X"] == pytest.approx(0.0, abs=0.05)
    assert world.axes["Y"] == pytest.approx(100.0, abs=0.05)


def test_g0_moves_and_m400_waits(base_layout: Layout) -> None:
    world, firmware = make_firmware(base_layout)
    firmware.handle_line("G28")
    world.clock.advance_by(30.0)
    world.update()
    reply = firmware.handle_line("G0 X100 Y50 F6000")
    assert reply.lines == ["ok"]
    assert not reply.wait_motion
    assert world.moving()
    wait = firmware.handle_line("M400")
    assert wait.lines == ["ok"]
    assert wait.wait_motion
    world.clock.advance_by(30.0)
    world.update()
    assert not world.moving()
    assert world.axes["X"] == pytest.approx(100.0, abs=0.05)
    assert world.axes["Y"] == pytest.approx(50.0, abs=0.05)
    assert not firmware.handle_line("M400").wait_motion


def test_g91_relative_move(base_layout: Layout) -> None:
    world, firmware = make_firmware(base_layout)
    firmware.handle_line("G28")
    world.clock.advance_by(30.0)
    world.update()
    firmware.handle_line("G91")
    firmware.handle_line("G0 X10")
    world.clock.advance_by(30.0)
    world.update()
    assert world.axes["X"] == pytest.approx(10.0, abs=0.05)
    firmware.handle_line("G90")
    firmware.handle_line("G0 X20")
    world.clock.advance_by(30.0)
    world.update()
    assert world.axes["X"] == pytest.approx(20.0, abs=0.05)


def test_m114_reply_parses_with_app_regex(base_layout: Layout) -> None:
    world, firmware = make_firmware(base_layout)
    reply = firmware.handle_line("M114")
    assert reply.lines[-1] == "ok"
    line = reply.lines[0]
    match = re.search(world.cfg.gcode.position_regex, line)
    assert match is not None
    assert set(match.groupdict()) == {"X", "Y", "Z", "U", "A", "B"}


def test_m115_reply(base_layout: Layout) -> None:
    _world, firmware = make_firmware(base_layout)
    reply = firmware.handle_line("M115")
    assert reply.lines[0].startswith("FIRMWARE_NAME:PnP-SimLab VERSION:")
    assert reply.lines[-1] == "ok"


def test_actuator_commands(base_layout: Layout) -> None:
    world, firmware = make_firmware(base_layout)
    reply = firmware.handle_line("M42 P10 S255")
    assert reply.lines == ["ok"]
    assert world.actuators["pump"]
    reply = firmware.handle_line("M42 P10 S0")
    assert reply.lines == ["ok"]
    assert not world.actuators["pump"]


def test_sensor_command_parses_with_app_regex(base_layout: Layout) -> None:
    world, firmware = make_firmware(base_layout)
    reply = firmware.handle_line("M105")
    assert reply.lines[-1] == "ok"
    line = reply.lines[0]
    for sensor in world.cfg.sensors:
        pattern = world.cfg.gcode.sensor_regex[sensor]
        match = re.search(pattern, line)
        assert match is not None
        assert match.group("value") is not None


def test_unknown_command(base_layout: Layout) -> None:
    _world, firmware = make_firmware(base_layout)
    reply = firmware.handle_line("Q42")
    assert reply.lines == ["error: unknown command Q42"]


def test_soft_limit_refused_without_moving(base_layout: Layout) -> None:
    world, firmware = make_firmware(base_layout)
    firmware.handle_line("G28")
    world.clock.advance_by(30.0)
    world.update()
    reply = firmware.handle_line("G0 X999")
    assert reply.lines == ["error: soft limit X"]
    assert not world.moving()
    assert world.axes["X"] == pytest.approx(0.0, abs=0.05)


def test_m112_latches_estop(base_layout: Layout) -> None:
    world, firmware = make_firmware(base_layout)
    firmware.handle_line("G28")
    world.clock.advance_by(30.0)
    world.update()
    firmware.handle_line("M42 P10 S255")
    firmware.handle_line("G0 X100")
    reply = firmware.handle_line("M112")
    assert reply.lines == ["ok"]
    assert world.estop
    assert not world.moving()
    assert not any(world.actuators.values())
    assert firmware.handle_line("M114").lines == ["!! estop"]
    assert firmware.handle_line("G0 X10").lines == ["!! estop"]
    reply = firmware.handle_line("M999")
    assert reply.lines == ["ok"]
    assert not world.estop
    assert firmware.handle_line("M114").lines[-1] == "ok"


def test_blank_line_is_ignored(base_layout: Layout) -> None:
    _world, firmware = make_firmware(base_layout)
    assert firmware.handle_line("   ").lines == []
