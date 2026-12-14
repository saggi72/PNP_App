"""Tests for the simulated world and the pick/place engine."""
from __future__ import annotations

import pytest

from pnp_simlab.engine.pickplace import PickPlaceEngine
from pnp_simlab.engine.world import (
    FeederEmptyError,
    FeederJamError,
    PartPose,
    SoftLimitError,
    World,
)
from pnp_simlab.model.components import Gantry, TapeFeeder
from pnp_simlab.model.layout import Layout


def make_world(layout: Layout) -> World:
    return World(layout)


def place_nozzle_at(world: World, feeder_id: str, nozzle_id: str = "n1") -> None:
    feeder = world.feeders[feeder_id]
    nozzle = world.nozzles[nozzle_id]
    world.axes["X"] = feeder.pickup_x_mm - nozzle.offset_x_mm
    world.axes["Y"] = feeder.pickup_y_mm - nozzle.offset_y_mm
    world.axes[nozzle.z_axis] = world.cfg.axis(nozzle.z_axis).soft_min_mm


def test_world_builds_from_layout(base_layout: Layout) -> None:
    world = make_world(base_layout)
    assert set(world.axes) == {"X", "Y", "Z1", "Z2", "A", "B"}
    assert set(world.nozzles) == {"n1", "n2"}
    assert "f1" in world.feeders
    assert world.feeders["f1"].pickup_x_mm == pytest.approx(50.0)
    assert world.feeders["f1"].pickup_y_mm == pytest.approx(395.0)


def test_move_completes_with_clock(base_layout: Layout) -> None:
    world = make_world(base_layout)
    world.start_move({"X": 100.0, "Y": 50.0}, feedrate_mm_s=100.0)
    assert world.moving()
    world.clock.advance_by(0.5)
    world.update()
    assert world.axes["X"] == pytest.approx(47.5)
    world.clock.advance_by(5.0)
    world.update()
    assert not world.moving()
    assert world.axes["X"] == pytest.approx(100.0, abs=0.05)
    assert world.axes["Y"] == pytest.approx(50.0, abs=0.05)


def test_move_respects_soft_limit(base_layout: Layout) -> None:
    world = make_world(base_layout)
    with pytest.raises(SoftLimitError) as excinfo:
        world.start_move({"X": 500.0})
    assert excinfo.value.axis == "X"


def test_home_sets_homed_flag(base_layout: Layout) -> None:
    world = make_world(base_layout)
    world.axes["X"] = 100.0
    world.home()
    world.clock.advance_by(10.0)
    world.update()
    assert world.homed
    assert world.axes["X"] == pytest.approx(0.0, abs=0.05)


def test_backlash_on_direction_reversal(base_layout: Layout) -> None:
    gantry = base_layout.first("gantry")
    assert isinstance(gantry, Gantry)
    gantry.position_noise_sigma_mm = 0.0
    gantry.lost_step_probability = 0.0
    world = make_world(base_layout)
    world.start_move({"X": 10.0})
    world.clock.advance_by(5.0)
    world.update()
    world.start_move({"X": 0.0})
    world.clock.advance_by(5.0)
    world.update()
    assert world.axes["X"] == pytest.approx(gantry.backlash_mm)


def test_pick_success(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    place_nozzle_at(world, "f1")
    result = engine.pick("n1", "f1")
    assert result.ok
    assert result.part_code == "R0603"
    assert world.nozzles["n1"].part is not None
    assert world.feeders["f1"].count == 999


def test_pick_not_at_pocket(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    world.axes["X"] = 200.0
    world.axes["Y"] = 200.0
    world.axes["Z1"] = -30.0
    result = engine.pick("n1", "f1")
    assert not result.ok
    assert result.reason == "not at pocket"


def test_pick_vacuum_off(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    place_nozzle_at(world, "f1")
    result = engine.pick("n1", "f1")
    assert not result.ok
    assert result.reason == "vacuum off"


def test_pick_z_not_touching(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    place_nozzle_at(world, "f1")
    world.axes["Z1"] = 0.0
    result = engine.pick("n1", "f1")
    assert not result.ok
    assert result.reason == "z not touching"


def test_pick_empty_feeder(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    place_nozzle_at(world, "f1")
    world.feeders["f1"].count = 0
    result = engine.pick("n1", "f1")
    assert not result.ok
    assert result.reason == "empty"


def test_pick_jammed_feeder(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    place_nozzle_at(world, "f1")
    world.feeders["f1"].jammed = True
    result = engine.pick("n1", "f1")
    assert not result.ok
    assert result.reason == "jam"


def test_pick_tip_incompatible(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    place_nozzle_at(world, "f1")
    world.feeders["f1"].package = "0201"
    result = engine.pick("n1", "f1")
    assert not result.ok
    assert result.reason == "tip incompatible"


def test_pick_without_tip(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    place_nozzle_at(world, "f1")
    del world.nozzle_tips["n1"]
    result = engine.pick("n1", "f1")
    assert not result.ok
    assert result.reason == "no tip"


def test_place_records_result(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    place_nozzle_at(world, "f1")
    assert engine.pick("n1", "f1").ok
    world.axes["X"] = 150.0
    world.axes["Y"] = 150.0
    result = engine.place("n1", 150.0, 150.0, ref="R1")
    assert result is not None
    assert result.ref == "R1"
    assert result.error_mm < 1.0
    assert world.nozzles["n1"].part is None
    assert len(world.placements) == 1


def test_place_without_part_returns_none(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    assert engine.place("n1", 100.0, 100.0) is None


def test_pressure_targets(base_layout: Layout) -> None:
    pump = base_layout.first("vacuum_pump")
    assert pump is not None
    pump.noise_kpa = 0.0
    world = make_world(base_layout)
    world.set_actuator("n1_vac", True)
    world.update_pressures(10.0)
    assert world.read_sensor("n1_pressure") == pytest.approx(pump.pressure_open_kpa)
    world.nozzles["n1"].part = PartPose(part_code="R0603", x_mm=0.0, y_mm=0.0)
    world.update_pressures(10.0)
    assert world.read_sensor("n1_pressure") == pytest.approx(pump.pressure_with_part_kpa)
    world.set_actuator("n1_vac", False)
    world.update_pressures(100.0)
    assert world.read_sensor("n1_pressure") == pytest.approx(pump.pressure_off_kpa)


def test_feed_decrements_count(base_layout: Layout) -> None:
    world = make_world(base_layout)
    world.feed("f1", 4.0)
    assert world.feeders["f1"].count == 999


def test_feed_empty_raises(base_layout: Layout) -> None:
    world = make_world(base_layout)
    world.feeders["f1"].count = 0
    with pytest.raises(FeederEmptyError):
        world.feed("f1")


def test_feed_jam_raises(base_layout: Layout) -> None:
    world = make_world(base_layout)
    world.feeders["f1"].jam_probability = 1.0
    with pytest.raises(FeederJamError):
        world.feed("f1")
    assert world.feeders["f1"].jammed
    world.clear_feeder("f1")
    assert not world.feeders["f1"].jammed


def test_same_seed_same_results(base_layout: Layout) -> None:
    first = make_world(base_layout)
    second = make_world(base_layout)
    for world in (first, second):
        engine = PickPlaceEngine(world)
        world.set_actuator("n1_vac", True)
        place_nozzle_at(world, "f1")
        assert engine.pick("n1", "f1").ok
        world.axes["X"] = 150.0
        world.axes["Y"] = 150.0
        engine.place("n1", 150.0, 150.0, ref="R1")
    assert first.placements == second.placements


def test_different_seed_changes_noise(base_layout: Layout) -> None:
    first = make_world(base_layout)
    other = base_layout.model_copy(deep=True)
    other.seed = 99
    second = make_world(other)
    for world in (first, second):
        engine = PickPlaceEngine(world)
        world.set_actuator("n1_vac", True)
        place_nozzle_at(world, "f1")
        assert engine.pick("n1", "f1").ok
        world.axes["X"] = 150.0
        world.axes["Y"] = 150.0
        engine.place("n1", 150.0, 150.0, ref="R1")
    assert first.placements[0].actual_x_mm != second.placements[0].actual_x_mm


def test_tape_feeder_pickup_point(base_layout: Layout) -> None:
    feeder = base_layout.first("tape_feeder")
    assert isinstance(feeder, TapeFeeder)
    world = make_world(base_layout)
    state = world.feeders[feeder.id]
    assert state.pickup_x_mm == pytest.approx(feeder.x_mm + feeder.footprint_x_mm / 2.0)
    assert state.pickup_y_mm == pytest.approx(feeder.y_mm + feeder.footprint_y_mm - 5.0)
