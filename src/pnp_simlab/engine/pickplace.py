"""Pick and place logic on top of the world."""
from __future__ import annotations

import math
from dataclasses import dataclass

from pnp_simlab.engine.world import PartPose, PlacementResult, World

PICK_TOLERANCE_MM = 0.3
Z_TOUCH_TOLERANCE_MM = 1.0
STANDING_PROBABILITY = 0.02
PLACE_GOAL_MM = 0.03

PACKAGE_TIPS: dict[str, set[str]] = {
    "0201": {"501"},
    "0402": {"501", "502"},
    "0603": {"502", "503"},
    "0805": {"503", "504"},
    "1206": {"504"},
    "SOIC8": {"505"},
    "QFP": {"505"},
}


@dataclass
class PickResult:
    """Outcome of one pick attempt."""

    ok: bool
    reason: str
    part_code: str = ""
    standing: bool = False


class PickPlaceEngine:
    """Pick from feeders and place onto the board."""

    def __init__(self, world: World) -> None:
        self.world = world

    def pick(self, nozzle_id: str, feeder_id: str) -> PickResult:
        """Try to pick a part from a feeder with the given nozzle."""
        world = self.world
        nozzle = world.nozzles.get(nozzle_id)
        if nozzle is None:
            return self._fail(f"unknown nozzle {nozzle_id}")
        feeder = world.feeders.get(feeder_id)
        if feeder is None:
            return self._fail(f"unknown feeder {feeder_id}")
        if nozzle.part is not None:
            return self._fail("nozzle occupied")
        if feeder.jammed:
            return self._fail("jam")
        if feeder.count <= 0:
            return self._fail("empty")
        if not world.actuators[nozzle.vacuum_actuator]:
            return self._fail("vacuum off")
        tip = world.nozzle_tips.get(nozzle_id)
        if tip is None:
            return self._fail("no tip")
        allowed = PACKAGE_TIPS.get(feeder.package)
        if allowed is not None and tip.tip_type not in allowed:
            return self._fail("tip incompatible")
        nozzle_x = world.axes["X"] + nozzle.offset_x_mm
        nozzle_y = world.axes["Y"] + nozzle.offset_y_mm
        distance = math.hypot(nozzle_x - feeder.pickup_x_mm, nozzle_y - feeder.pickup_y_mm)
        if distance > PICK_TOLERANCE_MM:
            return self._fail("not at pocket")
        z_bottom = world.cfg.axis(nozzle.z_axis).soft_min_mm
        if world.axes[nozzle.z_axis] > z_bottom + Z_TOUCH_TOLERANCE_MM:
            return self._fail("z not touching")
        rng = world.rng
        offset_x = float(rng.normal(0.0, feeder.pocket_offset_sigma_mm))
        offset_y = float(rng.normal(0.0, feeder.pocket_offset_sigma_mm))
        angle = float(rng.normal(0.0, 2.0))
        standing = bool(rng.random() < STANDING_PROBABILITY) or world.force_standing
        part_code = "WRONG" if feeder_id in world.wrong_part_feeders else feeder.part_code
        nozzle.part = PartPose(
            part_code=part_code,
            x_mm=offset_x,
            y_mm=offset_y,
            rotation_deg=angle,
            standing=standing,
        )
        feeder.count -= 1
        if world.faults is not None:
            world.faults.on_pick()
        world.events.add(
            world.clock.sim_time,
            "pick",
            f"{nozzle_id} <- {feeder_id}: ok {part_code}"
            + (" standing" if standing else ""),
        )
        return PickResult(True, "ok", part_code=part_code, standing=standing)

    def _fail(self, reason: str) -> PickResult:
        """Log a failed pick so the results view can count it."""
        self.world.events.add(
            self.world.clock.sim_time, "pick", f"fail: {reason}"
        )
        return PickResult(False, reason)

    def place(
        self,
        nozzle_id: str,
        x_mm: float,
        y_mm: float,
        rotation_deg: float = 0.0,
        ref: str = "",
    ) -> PlacementResult | None:
        """Place the part held by the nozzle at the given board position."""
        world = self.world
        nozzle = world.nozzles.get(nozzle_id)
        if nozzle is None or nozzle.part is None:
            return None
        part = nozzle.part
        nozzle_x = world.axes["X"] + nozzle.offset_x_mm
        nozzle_y = world.axes["Y"] + nozzle.offset_y_mm
        actual_x = nozzle_x + part.x_mm
        actual_y = nozzle_y + part.y_mm
        error = math.hypot(actual_x - x_mm, actual_y - y_mm)
        result = PlacementResult(
            ref=ref or f"P{len(world.placements) + 1}",
            part_code=part.part_code,
            target_x_mm=x_mm,
            target_y_mm=y_mm,
            actual_x_mm=actual_x,
            actual_y_mm=actual_y,
            error_mm=error,
            standing=part.standing,
            sim_time=world.clock.sim_time,
        )
        world.placements.append(result)
        nozzle.part = None
        world.events.add(
            world.clock.sim_time,
            "place",
            f"{nozzle_id} -> {result.ref} at ({x_mm:.3f}, {y_mm:.3f}) "
            f"error {error:.4f} mm" + (" standing" if result.standing else ""),
        )
        return result
