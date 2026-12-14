"""Fault injection: every fault can fire by hand, at a time, after N picks or by chance."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from pnp_simlab.engine.world import World


class FaultKind(StrEnum):
    """Every injectable fault from the master prompt."""

    DISCONNECT = "disconnect"
    NO_OK = "no_ok"
    M400_HANG = "m400_hang"
    LOST_STEP = "lost_step"
    HOME_SWITCH = "home_switch"
    VACUUM_LEAK = "vacuum_leak"
    SENSOR_STUCK = "sensor_stuck"
    FEEDER_JAM = "feeder_jam"
    FEEDER_EMPTY = "feeder_empty"
    TAPE_DRIFT = "tape_drift"
    WRONG_PART = "wrong_part"
    PART_STANDING = "part_standing"
    PART_DROP = "part_drop"
    CAMERA_LOST = "camera_lost"
    CAMERA_BLUR = "camera_blur"
    CAMERA_BRIGHTNESS = "camera_brightness"
    ESTOP = "estop"
    DOOR_OPEN = "door_open"


class TriggerMode(StrEnum):
    """How a fault fires."""

    MANUAL = "manual"
    AT_TIME = "at_time"
    AFTER_PICKS = "after_picks"
    PROBABILITY = "probability"


@dataclass
class FaultSpec:
    """One scheduled or manual fault."""

    kind: FaultKind
    mode: TriggerMode = TriggerMode.MANUAL
    at_time_s: float = 0.0
    after_picks: int = 0
    probability: float = 0.0
    target: str = ""
    value: float = 0.0


class FaultManager:
    """Schedules faults and applies their effect to the world."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.specs: list[FaultSpec] = []
        self.active: dict[FaultKind, FaultSpec] = {}
        self._picks = 0
        world.faults = self

    def add(self, spec: FaultSpec) -> None:
        """Register a fault; manual faults wait for ``trigger``."""
        self.specs.append(spec)

    def trigger(self, kind: FaultKind, target: str = "", value: float = 0.0) -> None:
        """Activate a fault by hand."""
        self._activate(FaultSpec(kind=kind, mode=TriggerMode.MANUAL, target=target, value=value))

    def update(self) -> None:
        """Fire every AT_TIME fault whose time has come."""
        now = self.world.clock.sim_time
        for spec in self.specs:
            if (
                spec.mode is TriggerMode.AT_TIME
                and spec.kind not in self.active
                and now >= spec.at_time_s
            ):
                self._activate(spec)

    def on_pick(self) -> None:
        """Count a pick and fire AFTER_PICKS faults that are due."""
        self._picks += 1
        for spec in self.specs:
            if (
                spec.mode is TriggerMode.AFTER_PICKS
                and spec.kind not in self.active
                and self._picks >= spec.after_picks
            ):
                self._activate(spec)

    def on_event(self, name: str) -> None:
        """Roll PROBABILITY faults for one event."""
        for spec in self.specs:
            if (
                spec.mode is TriggerMode.PROBABILITY
                and spec.kind not in self.active
                and self.world.rng.random() < spec.probability
            ):
                self._activate(spec)

    def is_active(self, kind: FaultKind) -> bool:
        """True when the fault is currently active."""
        return kind in self.active

    def reset(self) -> None:
        """Drop every scheduled and active fault."""
        self.active.clear()
        self.specs.clear()
        self._picks = 0

    def clear(self, kind: FaultKind) -> None:
        """Deactivate a fault and undo its world effect where possible."""
        spec = self.active.pop(kind, None)
        if spec is None:
            return
        world = self.world
        if kind is FaultKind.DISCONNECT:
            world.disconnected = False
        elif kind is FaultKind.NO_OK:
            world.suppress_ok = False
        elif kind is FaultKind.M400_HANG:
            world.m400_hang = False
        elif kind is FaultKind.LOST_STEP:
            world.lost_step_override = False
        elif kind is FaultKind.HOME_SWITCH:
            world.home_switch_broken = False
        elif kind is FaultKind.VACUUM_LEAK:
            world.vacuum_leak = False
        elif kind is FaultKind.SENSOR_STUCK:
            world.stuck_sensors.pop(spec.target, None)
        elif kind is FaultKind.FEEDER_JAM:
            feeder = world.feeders.get(spec.target)
            if feeder is not None:
                feeder.jammed = False
        elif kind is FaultKind.WRONG_PART:
            world.wrong_part_feeders.discard(spec.target)
        elif kind is FaultKind.PART_STANDING:
            world.force_standing = False
        elif kind is FaultKind.PART_DROP:
            world.drop_parts = False
        elif kind in (
            FaultKind.CAMERA_LOST,
            FaultKind.CAMERA_BLUR,
            FaultKind.CAMERA_BRIGHTNESS,
        ):
            world.camera_faults.pop(spec.target or "top", None)
        elif kind is FaultKind.ESTOP:
            world.estop = False
        elif kind is FaultKind.DOOR_OPEN:
            world.door_open = False

    def _activate(self, spec: FaultSpec) -> None:
        self.active[spec.kind] = spec
        self._apply(spec)
        self.world.events.add(
            self.world.clock.sim_time,
            "fault",
            f"{spec.kind} activated"
            + (f" target={spec.target}" if spec.target else "")
            + (f" value={spec.value:g}" if spec.value else ""),
        )

    def _apply(self, spec: FaultSpec) -> None:
        world = self.world
        kind = spec.kind
        if kind is FaultKind.DISCONNECT:
            world.disconnected = True
        elif kind is FaultKind.NO_OK:
            world.suppress_ok = True
        elif kind is FaultKind.M400_HANG:
            world.m400_hang = True
        elif kind is FaultKind.LOST_STEP:
            world.lost_step_override = True
        elif kind is FaultKind.HOME_SWITCH:
            world.home_switch_broken = True
        elif kind is FaultKind.VACUUM_LEAK:
            world.vacuum_leak = True
        elif kind is FaultKind.SENSOR_STUCK:
            world.stuck_sensors[spec.target] = spec.value
        elif kind is FaultKind.FEEDER_JAM:
            feeder = world.feeders.get(spec.target)
            if feeder is not None:
                feeder.jammed = True
        elif kind is FaultKind.FEEDER_EMPTY:
            feeder = world.feeders.get(spec.target)
            if feeder is not None:
                feeder.count = 0
        elif kind is FaultKind.TAPE_DRIFT:
            feeder = world.feeders.get(spec.target)
            if feeder is not None:
                feeder.pocket_offset_sigma_mm += spec.value if spec.value > 0.0 else 0.2
        elif kind is FaultKind.WRONG_PART:
            world.wrong_part_feeders.add(spec.target)
        elif kind is FaultKind.PART_STANDING:
            world.force_standing = True
        elif kind is FaultKind.PART_DROP:
            world.drop_parts = True
        elif kind in (
            FaultKind.CAMERA_LOST,
            FaultKind.CAMERA_BLUR,
            FaultKind.CAMERA_BRIGHTNESS,
        ):
            world.camera_faults[spec.target or "top"] = str(kind)
        elif kind is FaultKind.ESTOP:
            world.estop = True
        elif kind is FaultKind.DOOR_OPEN:
            world.door_open = True
