"""G-code motion driver for Marlin, Duet (RepRapFirmware) and GRBL controllers.

Commands and reply patterns come from the machine configuration; the optional
:class:`~pnp_studio.hal.dialects.Dialect` adds firmware quirks: "busy" keep-alive
lines, GRBL's realtime ``?`` status report (no ``ok``), soft-reset E-STOP and
optional ``N<line> ...*<checksum>`` framing for Marlin/Duet.
"""
from __future__ import annotations

import logging
import math
import re
import threading
import time
from collections.abc import Callable

from pnp_studio.config.schema import AxisConfig, MachineConfig
from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.hal.dialects import Dialect, dialect, with_line_number
from pnp_studio.transport.base import Transport

LineListener = Callable[[str, str], None]  # (direction ">" or "<", line)


logger = logging.getLogger(__name__)
STALE_OK_WAIT_S = 0.2


class GcodeMotionDriver:
    """MotionDriver implementation that sends G-code lines over a transport."""

    def __init__(
        self,
        transport: Transport,
        cfg: MachineConfig,
        flavor: str | None = None,
        line_numbers: bool = False,
    ) -> None:
        self._transport = transport
        self._cfg = cfg
        self._dialect: Dialect | None = dialect(flavor) if flavor else None
        self._line_numbers = bool(
            line_numbers and (self._dialect is None or self._dialect.supports_checksum)
        )
        self._next_line = 1
        self._ok = re.compile(cfg.gcode.ok_regex)
        self._error = re.compile(cfg.gcode.error_regex)
        self._busy = re.compile(self._dialect.busy_regex) if self._dialect else None
        self._position = re.compile(cfg.gcode.position_regex)
        self._sensor_patterns = {
            name: re.compile(pattern) for name, pattern in cfg.gcode.sensor_regex.items()
        }
        self._letter_to_axis = {axis.gcode_letter: axis.name for axis in cfg.axes}
        self._lock = threading.RLock()
        self.listeners: list[LineListener] = []

    @property
    def flavor(self) -> str:
        """Firmware flavor name ('' for a plain configuration-driven driver)."""
        return self._dialect.flavor if self._dialect else ""

    def connect(self) -> str:
        self._transport.open()
        self._next_line = 1
        if self._line_numbers:
            self._command("M110 N0", self._cfg.motion.command_timeout_s, numbered=False)
        lines = self._command(self._cfg.gcode.firmware_cmd, self._cfg.motion.command_timeout_s)
        return "\n".join(lines)

    def reconnect(self) -> str:
        """Close and reopen the link (after a lost connection)."""
        self.disconnect()
        return self.connect()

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
        """Absolute move; refuses non-finite values and targets outside the soft limits."""
        if not targets:
            raise PnpError(ErrorCode.INTERNAL, "empty move target")
        parts = [self._cfg.gcode.move_cmd]
        slowest = math.inf
        for name, value in targets.items():
            axis = self._axis(name)
            if not math.isfinite(value):
                raise PnpError(ErrorCode.SOFT_LIMIT, f"{name}={value!r} is not a number")
            if value < axis.soft_min_mm or value > axis.soft_max_mm:
                raise PnpError(
                    ErrorCode.SOFT_LIMIT,
                    f"{name}={value:.3f} outside [{axis.soft_min_mm}, {axis.soft_max_mm}]",
                )
            slowest = min(slowest, axis.max_feedrate_mm_s)
            parts.append(f"{axis.gcode_letter}{value:.3f}")
        if not math.isfinite(feedrate_mm_s) or feedrate_mm_s <= 0:
            raise PnpError(ErrorCode.INTERNAL, f"bad feedrate {feedrate_mm_s!r}")
        parts.append(f"F{min(feedrate_mm_s, slowest) * 60:.0f}")
        self._command(" ".join(parts), self._cfg.motion.command_timeout_s)

    def wait_motion_done(self, timeout_s: float) -> None:
        self._command(self._cfg.gcode.wait_cmd, timeout_s)

    def get_position(self) -> dict[str, float]:
        timeout = self._cfg.motion.command_timeout_s
        if self._dialect is not None and self._dialect.position_is_status:
            lines = self._status_query(self._cfg.gcode.position_cmd, timeout)
        else:
            lines = self._command(self._cfg.gcode.position_cmd, timeout)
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
        # Sent without waiting for the lock or a reply: it must get out immediately.
        self._transport.write_line(self._cfg.gcode.estop_cmd)
        self._notify(">", self._cfg.gcode.estop_cmd)

    def send_raw(self, line: str, timeout_s: float | None = None) -> list[str]:
        """Send one console line and return the reply lines before ``ok``.

        Absolute G0/G1 lines are checked against the soft limits like :meth:`move`
        (a G91 relative mode set from the console is not tracked).
        """
        line = line.strip()
        self._check_raw_move(line)
        return self._command(line, timeout_s or self._cfg.motion.command_timeout_s)

    def _check_raw_move(self, line: str) -> None:
        words = line.upper().split()
        if words and re.fullmatch(r"N\d+", words[0]):
            words = words[1:]
        if not words or not re.fullmatch(r"G0*[01]", words[0]):
            return
        by_letter = {axis.gcode_letter.upper(): axis for axis in self._cfg.axes}
        for word in words[1:]:
            axis = by_letter.get(word[:1])
            if axis is None or word[:1] == "F":
                continue
            try:
                value = float(word[1:])
            except ValueError as exc:
                raise PnpError(ErrorCode.SOFT_LIMIT, f"bad value {word!r}") from exc
            if not math.isfinite(value) or not axis.soft_min_mm <= value <= axis.soft_max_mm:
                raise PnpError(ErrorCode.SOFT_LIMIT, f"{axis.name}={word[1:]} outside soft limits")

    # -- protocol -----------------------------------------------------------------
    def _notify(self, direction: str, line: str) -> None:
        for listener in list(self.listeners):
            try:
                listener(direction, line)
            except Exception:
                logger.exception("console listener failed; removing it")
                if listener in self.listeners:
                    self.listeners.remove(listener)

    def _frame(self, line: str, numbered: bool) -> str:
        if not (numbered and self._line_numbers):
            return line
        framed = with_line_number(line, self._next_line)
        self._next_line += 1
        return framed

    def _command(self, line: str, timeout_s: float, numbered: bool = True) -> list[str]:
        with self._lock:
            self._drain()
            framed = self._frame(line, numbered)
            self._transport.write_line(framed)
            self._notify(">", framed)
            responses: list[str] = []
            deadline = time.monotonic() + timeout_s
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise PnpError(ErrorCode.COMMAND_TIMEOUT, line)
                reply = self._transport.read_line(remaining)
                if reply is None:
                    raise PnpError(ErrorCode.COMMAND_TIMEOUT, line)
                self._notify("<", reply)
                if self._busy is not None and self._busy.search(reply):
                    deadline = time.monotonic() + timeout_s  # firmware is alive, keep waiting
                    continue
                if self._error.search(reply):
                    self._skip_until_ok()
                    raise PnpError(_error_code(reply), f"{line}: {reply}")
                if self._ok.search(reply):
                    if reply.strip() != "ok":  # Marlin: "ok T:25.0 /0.0" carries data
                        responses.append(reply)
                    return responses
                responses.append(reply)

    def _drain(self) -> None:
        """Drop replies left over from a timed-out or failed command (stale ``ok``)."""
        for _ in range(1000):
            stale = self._transport.read_line(0.0)
            if stale is None:
                return
            self._notify("<", stale)

    def _skip_until_ok(self, timeout_s: float = STALE_OK_WAIT_S) -> None:
        """After an error line Marlin/Duet still send ``ok``: consume it."""
        if self._dialect is not None and self._dialect.flavor == "grbl":
            return
        deadline = time.monotonic() + timeout_s
        while (remaining := deadline - time.monotonic()) > 0:
            reply = self._transport.read_line(remaining)
            if reply is None:
                return
            self._notify("<", reply)
            if self._ok.search(reply):
                return

    def _status_query(self, line: str, timeout_s: float) -> list[str]:
        """GRBL realtime query: read until the status report, no ``ok`` follows."""
        with self._lock:
            self._transport.write_line(line)
            self._notify(">", line)
            deadline = time.monotonic() + timeout_s
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise PnpError(ErrorCode.COMMAND_TIMEOUT, line)
                reply = self._transport.read_line(remaining)
                if reply is None:
                    raise PnpError(ErrorCode.COMMAND_TIMEOUT, line)
                self._notify("<", reply)
                if self._error.search(reply):
                    raise PnpError(_error_code(reply), f"{line}: {reply}")
                if reply.startswith("<"):
                    return [reply]

    def _axis(self, name: str) -> AxisConfig:
        try:
            return self._cfg.axis(name)
        except KeyError as exc:
            raise PnpError(ErrorCode.INTERNAL, f"unknown axis {name!r}") from exc


def _error_code(reply: str) -> ErrorCode:
    """Map a firmware error line to a Studio error code."""
    text = reply.lower()
    if "alarm" in text and ("home" in text or ":9" in text or ":6" in text or ":8" in text):
        return ErrorCode.HOMING_FAILED
    if "limit" in text or "alarm:2" in text or "alarm:1" in text:
        return ErrorCode.SOFT_LIMIT
    if "not homed" in text or "home axes first" in text or "homing required" in text:
        return ErrorCode.NOT_HOMED
    return ErrorCode.FIRMWARE_ERROR
