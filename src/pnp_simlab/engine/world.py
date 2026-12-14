"""The simulated world: axes, actuators, nozzles, feeders, pressures, placements."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from pnp_simlab.engine.clock import SimClock
from pnp_simlab.engine.events import EventLog
from pnp_simlab.engine.kinematics import MultiAxisMove
from pnp_simlab.model.components import (
    Gantry,
    Head,
    ICTray,
    NozzleTip,
    StripFeeder,
    TapeFeeder,
    VacuumPump,
)
from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.model.layout import Layout

if TYPE_CHECKING:
    from pnp_simlab.engine.faults import FaultManager

VACUUM_PULL_RATE_KPA_S = 200.0
VACUUM_LEAK_LOSS_KPA = 30.0


class SoftLimitError(ValueError):
    """A move target lies outside the axis soft limits."""

    def __init__(self, axis: str) -> None:
        super().__init__(f"soft limit {axis}")
        self.axis = axis


class EstopError(RuntimeError):
    """A command was refused because the E-STOP is latched."""

    def __init__(self) -> None:
        super().__init__("estop")


class HomeSwitchError(RuntimeError):
    """The home switch of an axis is broken."""

    def __init__(self, axis: str) -> None:
        super().__init__(f"home switch {axis}")
        self.axis = axis


class FeederJamError(RuntimeError):
    """The feeder is jammed."""

    def __init__(self, feeder_id: str) -> None:
        super().__init__(f"{feeder_id} jam")
        self.feeder_id = feeder_id


class FeederEmptyError(RuntimeError):
    """The feeder has no parts left."""

    def __init__(self, feeder_id: str) -> None:
        super().__init__(f"{feeder_id} empty")
        self.feeder_id = feeder_id


@dataclass
class PartPose:
    """A part sitting on a nozzle, as an offset from the nozzle centre."""

    part_code: str
    x_mm: float
    y_mm: float
    rotation_deg: float = 0.0
    standing: bool = False


@dataclass
class NozzleState:
    """Runtime state of one nozzle."""

    id: str
    z_axis: str
    rotation_axis: str
    vacuum_actuator: str
    blow_actuator: str
    pressure_sensor: str
    offset_x_mm: float
    offset_y_mm: float
    part: PartPose | None = None


@dataclass
class FeederState:
    """Runtime state of one feeder."""

    id: str
    kind: str
    part_code: str
    package: str
    pitch_mm: float
    count: int
    jam_probability: float
    pocket_offset_sigma_mm: float
    pickup_x_mm: float
    pickup_y_mm: float
    width_mm: int = 0
    slot: str = ""
    jammed: bool = False


@dataclass
class PlacementResult:
    """One recorded placement with its target and actual position."""

    ref: str
    part_code: str
    target_x_mm: float
    target_y_mm: float
    actual_x_mm: float
    actual_y_mm: float
    error_mm: float
    standing: bool
    sim_time: float


class World:
    """Everything the simulation knows about the machine at one instant."""

    def __init__(self, layout: Layout) -> None:
        self.layout = layout
        self.cfg = layout_to_config(layout)
        self.rng = np.random.default_rng(layout.seed)
        self.clock = SimClock()
        self.events = EventLog()
        self.faults: FaultManager | None = None
        self.axes: dict[str, float] = {axis.name: 0.0 for axis in self.cfg.axes}
        self._limits = {
            axis.name: (axis.max_feedrate_mm_s, axis.max_accel_mm_s2) for axis in self.cfg.axes
        }
        self._soft = {
            axis.name: (axis.soft_min_mm, axis.soft_max_mm) for axis in self.cfg.axes
        }
        self._backlash = {axis.name: 0.0 for axis in self.cfg.axes}
        gantry = layout.first("gantry")
        if isinstance(gantry, Gantry):
            self._backlash["X"] = gantry.backlash_mm
            self._backlash["Y"] = gantry.backlash_mm
            self._noise_sigma = gantry.position_noise_sigma_mm
            self._lost_step_p = gantry.lost_step_probability
        else:
            self._noise_sigma = 0.0
            self._lost_step_p = 0.0
        self._last_direction: dict[str, float] = {axis: 0.0 for axis in self.axes}
        self._motion: MultiAxisMove | None = None
        self._motion_start = 0.0
        self._motion_directions: dict[str, float] = {}
        self._homing = False
        self.homed = False
        self.estop = False
        self.door_open = False
        self.disconnected = False
        self.suppress_ok = False
        self.m400_hang = False
        self.lost_step_override = False
        self.home_switch_broken = False
        self.vacuum_leak = False
        self.stuck_sensors: dict[str, float] = {}
        self.wrong_part_feeders: set[str] = set()
        self.force_standing = False
        self.drop_parts = False
        self.camera_faults: dict[str, str] = {}
        self.actuators: dict[str, bool] = {name: False for name in self.cfg.actuators}
        head = layout.first("head")
        offsets_x = head.nozzle_offset_x_mm if isinstance(head, Head) else []
        offsets_y = head.nozzle_offset_y_mm if isinstance(head, Head) else []
        self.nozzles: dict[str, NozzleState] = {}
        for index, nozzle in enumerate(self.cfg.nozzles):
            self.nozzles[nozzle.id] = NozzleState(
                id=nozzle.id,
                z_axis=nozzle.z_axis,
                rotation_axis=nozzle.rotation_axis,
                vacuum_actuator=nozzle.vacuum_actuator,
                blow_actuator=nozzle.blow_actuator,
                pressure_sensor=nozzle.pressure_sensor,
                offset_x_mm=offsets_x[index] if index < len(offsets_x) else 0.0,
                offset_y_mm=offsets_y[index] if index < len(offsets_y) else 0.0,
            )
        self.nozzle_tips: dict[str, NozzleTip] = {}
        for component in layout.components:
            if isinstance(component, NozzleTip) and component.location == "head":
                nozzle_id = f"n{component.nozzle_index + 1}"
                if nozzle_id in self.nozzles:
                    self.nozzle_tips[nozzle_id] = component
        self.feeders: dict[str, FeederState] = {
            feeder.id: feeder for feeder in self._build_feeders()
        }
        pump = layout.first("vacuum_pump")
        self.pump = pump if isinstance(pump, VacuumPump) else VacuumPump(id="pump")
        self._pressure_base = {
            sensor: self.pump.pressure_off_kpa for sensor in self.cfg.sensors
        }
        self.placements: list[PlacementResult] = []

    def _build_feeders(self) -> list[FeederState]:
        feeders: list[FeederState] = []
        for component in self.layout.components:
            if isinstance(component, TapeFeeder):
                feeders.append(
                    FeederState(
                        id=component.id,
                        kind="tape_feeder",
                        part_code=component.part_code,
                        package=component.package,
                        pitch_mm=float(component.pitch_mm),
                        count=component.count,
                        jam_probability=component.jam_probability,
                        pocket_offset_sigma_mm=component.pocket_offset_sigma_mm,
                        pickup_x_mm=component.x_mm + component.footprint_x_mm / 2.0,
                        pickup_y_mm=component.y_mm + component.footprint_y_mm - 5.0,
                        width_mm=component.width_mm,
                        slot=str(component.slot),
                    )
                )
            elif isinstance(component, StripFeeder):
                feeders.append(
                    FeederState(
                        id=component.id,
                        kind="strip_feeder",
                        part_code=component.part_code,
                        package=component.package,
                        pitch_mm=component.pitch_mm,
                        count=component.count,
                        jam_probability=0.0,
                        pocket_offset_sigma_mm=0.05,
                        pickup_x_mm=component.x_mm + component.footprint_x_mm / 2.0,
                        pickup_y_mm=component.y_mm + component.footprint_y_mm / 2.0,
                    )
                )
            elif isinstance(component, ICTray):
                feeders.append(
                    FeederState(
                        id=component.id,
                        kind="ic_tray",
                        part_code=component.part_code,
                        package=component.package,
                        pitch_mm=component.pitch_x_mm,
                        count=component.count,
                        jam_probability=0.0,
                        pocket_offset_sigma_mm=0.05,
                        pickup_x_mm=component.x_mm + component.footprint_x_mm / 2.0,
                        pickup_y_mm=component.y_mm + component.footprint_y_mm / 2.0,
                    )
                )
        return feeders

    def start_move(self, targets: dict[str, float], feedrate_mm_s: float | None = None) -> None:
        """Begin a coordinated move; targets are absolute axis positions."""
        if self.estop:
            raise EstopError()
        if self._motion is not None:
            raise RuntimeError("a move is already running")
        moves: dict[str, tuple[float, float]] = {}
        limits: dict[str, tuple[float, float]] = {}
        self._motion_directions = {}
        for axis, target in targets.items():
            if axis not in self.axes:
                raise KeyError(f"unknown axis {axis!r}")
            soft_min, soft_max = self._soft[axis]
            if not soft_min <= target <= soft_max:
                raise SoftLimitError(axis)
            start = self.axes[axis]
            direction = 1.0 if target >= start else -1.0
            effective = target
            if self._last_direction[axis] != 0.0 and direction != self._last_direction[axis]:
                effective = target - direction * self._backlash[axis]
            self._motion_directions[axis] = direction
            moves[axis] = (start, effective)
            max_speed, max_accel = self._limits[axis]
            speed = max_speed if feedrate_mm_s is None else min(feedrate_mm_s, max_speed)
            limits[axis] = (speed, max_accel)
        self._motion = MultiAxisMove(moves, limits)
        self._motion_start = self.clock.sim_time

    def home(self, axes: list[str] | None = None) -> None:
        """Move the given axes (default all) to their home position 0."""
        if self.home_switch_broken:
            raise HomeSwitchError((axes or list(self.axes))[0])
        names = axes if axes is not None else list(self.axes)
        self.start_move({axis: 0.0 for axis in names})
        self._homing = True

    def update(self) -> None:
        """Advance the world to the current simulation time."""
        if self._motion is None:
            return
        t = self.clock.sim_time - self._motion_start
        self.axes.update(self._motion.position_at(t))
        if self._motion.done_at(t):
            self._motion = None
            self._apply_arrival_effects()
            if self._homing:
                self._homing = False
                self.homed = True

    def _apply_arrival_effects(self) -> None:
        for axis, direction in self._motion_directions.items():
            self._last_direction[axis] = direction
            if axis not in ("X", "Y"):
                continue
            error = 0.0
            if self._noise_sigma > 0.0:
                error += float(self.rng.normal(0.0, self._noise_sigma))
            if self._lost_step_p > 0.0 and self.rng.random() < self._lost_step_p:
                error += direction * float(self.rng.uniform(0.05, 0.3))
            if self.lost_step_override:
                error += direction * float(self.rng.uniform(0.05, 0.3))
            if error != 0.0:
                self.axes[axis] += error
        if self.drop_parts:
            for nozzle in self.nozzles.values():
                if nozzle.part is not None:
                    self.events.add(
                        self.clock.sim_time,
                        "fault",
                        f"part {nozzle.part.part_code} dropped from {nozzle.id}",
                    )
                    nozzle.part = None

    def moving(self) -> bool:
        """True while a move is running."""
        return self._motion is not None

    def motion_remaining_s(self) -> float:
        """Simulation seconds left in the current move."""
        if self._motion is None:
            return 0.0
        return max(self._motion.duration - (self.clock.sim_time - self._motion_start), 0.0)

    def get_position(self) -> dict[str, float]:
        """Current axis positions."""
        return dict(self.axes)

    def set_actuator(self, name: str, on: bool) -> None:
        """Turn an actuator on or off."""
        if name not in self.actuators:
            raise KeyError(f"unknown actuator {name!r}")
        self.actuators[name] = on

    def read_sensor(self, name: str) -> float:
        """Read a pressure sensor with configured noise."""
        if name not in self._pressure_base:
            raise KeyError(f"unknown sensor {name!r}")
        if name in self.stuck_sensors:
            return self.stuck_sensors[name]
        return self._pressure_base[name] + float(self.rng.normal(0.0, self.pump.noise_kpa))

    def pressure_snapshot(self) -> dict[str, float]:
        """Current pressure per sensor without noise; for plots only."""
        return dict(self._pressure_base)

    def update_pressures(self, dt_s: float) -> None:
        """Move every pressure towards its target for dt_s simulation seconds."""
        for nozzle in self.nozzles.values():
            sensor = nozzle.pressure_sensor
            vacuum_on = self.actuators[nozzle.vacuum_actuator]
            if vacuum_on:
                target = (
                    self.pump.pressure_with_part_kpa
                    if nozzle.part is not None
                    else self.pump.pressure_open_kpa
                )
                if self.vacuum_leak:
                    target = min(target + VACUUM_LEAK_LOSS_KPA, self.pump.pressure_off_kpa)
                rate = VACUUM_PULL_RATE_KPA_S
            else:
                target = self.pump.pressure_off_kpa
                rate = self.pump.leak_rate_kpa_s
            current = self._pressure_base[sensor]
            delta = target - current
            step = rate * dt_s
            if abs(delta) <= step:
                self._pressure_base[sensor] = target
            else:
                self._pressure_base[sensor] = current + math.copysign(step, delta)

    def feed(self, feeder_id: str, mm: float | None = None) -> None:
        """Advance a feeder by one pocket and decrease its count."""
        feeder = self.feeders.get(feeder_id)
        if feeder is None:
            raise KeyError(f"unknown feeder {feeder_id!r}")
        if feeder.jammed:
            raise FeederJamError(feeder_id)
        if feeder.count <= 0:
            raise FeederEmptyError(feeder_id)
        if feeder.jam_probability > 0.0 and self.rng.random() < feeder.jam_probability:
            feeder.jammed = True
            raise FeederJamError(feeder_id)
        feeder.count -= 1

    def clear_feeder(self, feeder_id: str) -> None:
        """Clear a feeder jam."""
        feeder = self.feeders.get(feeder_id)
        if feeder is None:
            raise KeyError(f"unknown feeder {feeder_id!r}")
        feeder.jammed = False

    def emergency_stop(self) -> None:
        """Stop motion at the current position and turn every actuator off."""
        if self._motion is not None:
            t = self.clock.sim_time - self._motion_start
            self.axes.update(self._motion.position_at(t))
            self._motion = None
        for name in self.actuators:
            self.actuators[name] = False
        self.estop = True

    def reset(self) -> None:
        """Return the world to its initial state, keeping the fault manager."""
        faults = self.faults
        fresh = World(self.layout)
        self.__dict__.update(fresh.__dict__)
        self.faults = faults
        if faults is not None:
            faults.reset()
