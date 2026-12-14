"""G-code firmware emulator speaking the app's motion protocol.

Contract notes (see the master prompt section 4.1):

- Every command answers ``ok``; M114 and sensor commands answer their data
  line first and then ``ok`` so the app's driver consumes both.
- M400 answers ``ok`` only once the motion is finished on the simulation
  clock; the caller must advance the world while ``wait_motion`` is set.
- ASSUMPTION: G28 also answers ``ok`` only once homing is finished, because
  the app's ``GcodeMotionDriver.home`` waits for ``ok`` and then moves on.
- M112 stops at once, turns every actuator off and latches; every later
  command answers ``!! estop`` until M999.
"""
from __future__ import annotations

from dataclasses import dataclass

from pnp_simlab import __version__
from pnp_simlab.engine.world import (
    EstopError,
    HomeSwitchError,
    SoftLimitError,
    World,
)
from pnp_simlab.model.config_bridge import position_reply, sensor_reply


@dataclass
class Reply:
    """Reply lines for one command plus an optional motion wait."""

    lines: list[str]
    wait_motion: bool = False


class GcodeFirmware:
    """Emulates the STM32 g-code firmware on top of the world."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.absolute = True
        self._actuator_lookup: dict[str, tuple[str, bool]] = {}
        for name, command in world.cfg.gcode.actuator_on.items():
            self._actuator_lookup[_normalize(command)] = (name, True)
        for name, command in world.cfg.gcode.actuator_off.items():
            self._actuator_lookup[_normalize(command)] = (name, False)
        self._sensor_lookup: dict[str, list[str]] = {}
        for name, command in world.cfg.gcode.sensor_cmd.items():
            self._sensor_lookup.setdefault(_normalize(command), []).append(name)
        self._letter_to_axis = {axis.gcode_letter: axis.name for axis in world.cfg.axes}

    def handle_line(self, line: str) -> Reply:
        """Process one command line and return the reply."""
        text = _normalize(line)
        if not text:
            return Reply([])
        if self.world.estop:
            if text.upper() == "M999":
                self.world.estop = False
                self.world.events.add(self.world.clock.sim_time, "state", "estop cleared")
                return Reply(["ok"])
            return Reply(["!! estop"])
        upper = text.upper()
        if upper in ("G0", "G1") or upper.startswith(("G0 ", "G1 ")):
            return self._move(text)
        if upper == "G28" or upper.startswith("G28 "):
            return self._home(text)
        if upper == "G90":
            self.absolute = True
            return Reply(["ok"])
        if upper == "G91":
            self.absolute = False
            return Reply(["ok"])
        if upper == "M114":
            return Reply([position_reply(self.world.cfg, self.world.get_position()), "ok"])
        if upper == "M115":
            return Reply([f"FIRMWARE_NAME:PnP-SimLab VERSION:{__version__}", "ok"])
        if upper == "M400":
            return Reply(["ok"], wait_motion=self.world.moving())
        if upper == "M112":
            self.world.emergency_stop()
            self.world.events.add(self.world.clock.sim_time, "state", "estop latched")
            return Reply(["ok"])
        if upper == "M999":
            return Reply(["ok"])
        if text in self._actuator_lookup:
            name, on = self._actuator_lookup[text]
            self.world.set_actuator(name, on)
            return Reply(["ok"])
        if text in self._sensor_lookup:
            parts = []
            for sensor in self._sensor_lookup[text]:
                index = self.world.cfg.sensors.index(sensor)
                parts.append(sensor_reply(index, self.world.read_sensor(sensor)))
            return Reply([" ".join(parts), "ok"])
        return Reply([f"error: unknown command {text}"])

    def _move(self, text: str) -> Reply:
        words = text.split()
        targets: dict[str, float] = {}
        feedrate: float | None = None
        for word in words[1:]:
            letter = word[0].upper()
            try:
                value = float(word[1:])
            except ValueError:
                return Reply([f"error: unknown command {text}"])
            if letter == "F":
                feedrate = value / 60.0
            elif letter in self._letter_to_axis:
                axis = self._letter_to_axis[letter]
                targets[axis] = value if self.absolute else self.world.axes[axis] + value
            else:
                return Reply([f"error: unknown command {text}"])
        if not targets:
            return Reply(["ok"])
        if not self.world.homed:
            return Reply(["error: not homed"])
        try:
            self.world.start_move(targets, feedrate)
        except SoftLimitError as exc:
            return Reply([f"error: soft limit {exc.axis}"])
        except EstopError:
            return Reply(["!! estop"])
        except RuntimeError:
            return Reply(["error: busy"])
        return Reply(["ok"])

    def _home(self, text: str) -> Reply:
        words = text.split()
        axes: list[str] = []
        for word in words[1:]:
            letter = word[0].upper()
            if letter not in self._letter_to_axis:
                return Reply([f"error: unknown command {text}"])
            axes.append(self._letter_to_axis[letter])
        try:
            self.world.home(axes if axes else None)
        except HomeSwitchError as exc:
            return Reply([f"error: home switch {exc.axis}"])
        except EstopError:
            return Reply(["!! estop"])
        except RuntimeError:
            return Reply(["error: busy"])
        return Reply(["ok"], wait_motion=True)


def _normalize(line: str) -> str:
    return " ".join(line.split())
