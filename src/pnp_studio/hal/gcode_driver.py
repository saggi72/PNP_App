"""G-code motion driver speaking to the STM32 controller over a Transport."""
from __future__ import annotations

import re
import time

from pnp_studio.config.schema import AxisConfig, MachineConfig
from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.transport.base import Transport


class GcodeMotionDriver:
    """MotionDriver implementation that sends G-code lines over a transport."""

    def __init__(self, transport: Transport, cfg: MachineConfig) -> None:
        self._transport = transport
        self._cfg = cfg
        self._ok = re.compile(cfg.gcode.ok_regex)
        self._error = re.compile(cfg.gcode.error_regex)
        self._position = re.compile(cfg.gcode.position_regex)
        self._sensor_patterns = {
            name: re.compile(pattern) for name, pattern in cfg.gcode.sensor_regex.items()
        }
        self._letter_to_axis = {axis.gcode_letter: axis.name for axis in cfg.axes}

    def connect(self) -> str:
        self._transport.open()
        lines = self._command(self._cfg.gcode.firmware_cmd, self._cfg.motion.command_timeout_s)
        return "\n".join(lines)

    def disconnect(self) -> None:
        self._transport.close()

    def is_connected(self) -> bool:
        return self._transport.is_open()

    def home(self) -> None:
        try:
            self._command(self._cfg.gcode.home_cmd, self._cfg.motion.home_timeout_s)
        except PnpError as exc:
            raise PnpError(ErrorCode.HOMING_FAILED, str(exc)) from exc

    def move(self, targets: dict[str, float], feedrate_mm_s: float) -> None:
        parts = [self._cfg.gcode.move_cmd]
        for name, value in targets.items():
            axis = self._axis(name)
            parts.append(f"{axis.gcode_letter}{value:.3f}")
        parts.append(f"F{feedrate_mm_s * 60:.0f}")
        self._command(" ".join(parts), self._cfg.motion.command_timeout_s)

    def wait_motion_done(self, timeout_s: float) -> None:
        self._command(self._cfg.gcode.wait_cmd, timeout_s)

    def get_position(self) -> dict[str, float]:
        lines = self._command(self._cfg.gcode.position_cmd, self._cfg.motion.command_timeout_s)
        for line in lines:
            match = self._position.search(line)
            if match is None:
                continue
            return {
                self._letter_to_axis[letter]: float(value)
                for letter, value in match.groupdict().items()
                if letter in self._letter_to_axis and value is not None
            }
        raise PnpError(ErrorCode.INTERNAL, "position line not found in response")

    def set_actuator(self, name: str, on: bool) -> None:
        templates = self._cfg.gcode.actuator_on if on else self._cfg.gcode.actuator_off
        template = templates.get(name)
        if template is None:
            raise PnpError(ErrorCode.INTERNAL, f"unknown actuator {name!r}")
        self._command(template, self._cfg.motion.command_timeout_s)

    def read_sensor(self, name: str) -> float:
        command = self._cfg.gcode.sensor_cmd.get(name)
        pattern = self._sensor_patterns.get(name)
        if command is None or pattern is None:
            raise PnpError(ErrorCode.INTERNAL, f"unknown sensor {name!r}")
        lines = self._command(command, self._cfg.motion.command_timeout_s)
        for line in lines:
            match = pattern.search(line)
            if match is not None:
                return float(match.group("value"))
        raise PnpError(ErrorCode.INTERNAL, f"sensor {name!r} value not found")

    def emergency_stop(self) -> None:
        self._transport.write_line(self._cfg.gcode.estop_cmd)

    def _command(self, line: str, timeout_s: float) -> list[str]:
        self._transport.write_line(line)
        responses: list[str] = []
        deadline = time.monotonic() + timeout_s
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise PnpError(ErrorCode.COMMAND_TIMEOUT, line)
            reply = self._transport.read_line(remaining)
            if reply is None:
                raise PnpError(ErrorCode.COMMAND_TIMEOUT, line)
            if self._error.search(reply):
                raise PnpError(ErrorCode.FIRMWARE_ERROR, reply)
            if self._ok.search(reply):
                return responses
            responses.append(reply)

    def _axis(self, name: str) -> AxisConfig:
        try:
            return self._cfg.axis(name)
        except KeyError as exc:
            raise PnpError(ErrorCode.INTERNAL, f"unknown axis {name!r}") from exc
