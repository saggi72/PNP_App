"""Tests for fault injection and the event log."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from pnp_simlab.engine.faults import FaultKind, FaultManager, FaultSpec, TriggerMode
from pnp_simlab.engine.pickplace import PickPlaceEngine
from pnp_simlab.engine.world import HomeSwitchError, World
from pnp_simlab.model.components import Gantry
from pnp_simlab.model.layout import Layout


def make_world(layout: Layout) -> World:
    return World(layout)


def place_nozzle_at(world: World, feeder_id: str, nozzle_id: str = "n1") -> None:
    feeder = world.feeders[feeder_id]
    nozzle = world.nozzles[nozzle_id]
    world.axes["X"] = feeder.pickup_x_mm - nozzle.offset_x_mm
    world.axes["Y"] = feeder.pickup_y_mm - nozzle.offset_y_mm
    world.axes[nozzle.z_axis] = world.cfg.axis(nozzle.z_axis).soft_min_mm


def test_manual_faults_apply_their_effect(base_layout: Layout) -> None:
    world = make_world(base_layout)
    manager = FaultManager(world)
    manager.trigger(FaultKind.DISCONNECT)
    assert world.disconnected
    manager.trigger(FaultKind.NO_OK)
    assert world.suppress_ok
    manager.trigger(FaultKind.M400_HANG)
    assert world.m400_hang
    manager.trigger(FaultKind.LOST_STEP)
    assert world.lost_step_override
    manager.trigger(FaultKind.HOME_SWITCH)
    assert world.home_switch_broken
    manager.trigger(FaultKind.VACUUM_LEAK)
    assert world.vacuum_leak
    manager.trigger(FaultKind.SENSOR_STUCK, target="n1_pressure", value=-12.0)
    assert world.stuck_sensors["n1_pressure"] == pytest.approx(-12.0)
    manager.trigger(FaultKind.FEEDER_JAM, target="f1")
    assert world.feeders["f1"].jammed
    manager.trigger(FaultKind.FEEDER_EMPTY, target="f1")
    assert world.feeders["f1"].count == 0
    manager.trigger(FaultKind.TAPE_DRIFT, target="f1", value=0.5)
    assert world.feeders["f1"].pocket_offset_sigma_mm == pytest.approx(0.55)
    manager.trigger(FaultKind.WRONG_PART, target="f1")
    assert "f1" in world.wrong_part_feeders
    manager.trigger(FaultKind.PART_STANDING)
    assert world.force_standing
    manager.trigger(FaultKind.PART_DROP)
    assert world.drop_parts
    manager.trigger(FaultKind.CAMERA_LOST, target="top")
    assert world.camera_faults["top"] == "camera_lost"
    manager.trigger(FaultKind.CAMERA_BLUR, target="bottom")
    assert world.camera_faults["bottom"] == "camera_blur"
    manager.trigger(FaultKind.CAMERA_BRIGHTNESS, target="top")
    assert world.camera_faults["top"] == "camera_brightness"
    manager.trigger(FaultKind.ESTOP)
    assert world.estop
    manager.trigger(FaultKind.DOOR_OPEN)
    assert world.door_open


def test_clear_undoes_faults(base_layout: Layout) -> None:
    world = make_world(base_layout)
    manager = FaultManager(world)
    manager.trigger(FaultKind.FEEDER_JAM, target="f1")
    manager.clear(FaultKind.FEEDER_JAM)
    assert not world.feeders["f1"].jammed
    manager.trigger(FaultKind.ESTOP)
    manager.clear(FaultKind.ESTOP)
    assert not world.estop


def test_at_time_trigger(base_layout: Layout) -> None:
    world = make_world(base_layout)
    manager = FaultManager(world)
    manager.add(FaultSpec(kind=FaultKind.FEEDER_JAM, mode=TriggerMode.AT_TIME, at_time_s=1.0, target="f1"))
    manager.update()
    assert not manager.is_active(FaultKind.FEEDER_JAM)
    world.clock.advance_by(1.5)
    manager.update()
    assert manager.is_active(FaultKind.FEEDER_JAM)
    assert world.feeders["f1"].jammed


def test_after_picks_trigger(base_layout: Layout) -> None:
    world = make_world(base_layout)
    manager = FaultManager(world)
    manager.add(
        FaultSpec(kind=FaultKind.PART_STANDING, mode=TriggerMode.AFTER_PICKS, after_picks=2)
    )
    manager.on_pick()
    assert not manager.is_active(FaultKind.PART_STANDING)
    manager.on_pick()
    assert manager.is_active(FaultKind.PART_STANDING)


def test_probability_trigger(base_layout: Layout) -> None:
    world = make_world(base_layout)
    manager = FaultManager(world)
    manager.add(FaultSpec(kind=FaultKind.NO_OK, mode=TriggerMode.PROBABILITY, probability=1.0))
    manager.on_event("command")
    assert manager.is_active(FaultKind.NO_OK)
    other = make_world(base_layout)
    never = FaultManager(other)
    never.add(FaultSpec(kind=FaultKind.NO_OK, mode=TriggerMode.PROBABILITY, probability=0.0))
    for _ in range(50):
        never.on_event("command")
    assert not never.is_active(FaultKind.NO_OK)


def test_home_switch_fault_blocks_home(base_layout: Layout) -> None:
    world = make_world(base_layout)
    manager = FaultManager(world)
    manager.trigger(FaultKind.HOME_SWITCH)
    with pytest.raises(HomeSwitchError):
        world.home()


def test_lost_step_fault_adds_error(base_layout: Layout) -> None:
    gantry = base_layout.first("gantry")
    assert isinstance(gantry, Gantry)
    gantry.position_noise_sigma_mm = 0.0
    gantry.lost_step_probability = 0.0
    world = make_world(base_layout)
    manager = FaultManager(world)
    manager.trigger(FaultKind.LOST_STEP)
    world.start_move({"X": 100.0})
    world.clock.advance_by(5.0)
    world.update()
    assert world.axes["X"] != pytest.approx(100.0)


def test_vacuum_leak_weakens_vacuum(base_layout: Layout) -> None:
    pump = base_layout.first("vacuum_pump")
    assert pump is not None
    pump.noise_kpa = 0.0
    world = make_world(base_layout)
    manager = FaultManager(world)
    world.set_actuator("n1_vac", True)
    manager.trigger(FaultKind.VACUUM_LEAK)
    world.update_pressures(10.0)
    assert world.read_sensor("n1_pressure") > pump.pressure_open_kpa


def test_sensor_stuck_returns_fixed_value(base_layout: Layout) -> None:
    world = make_world(base_layout)
    manager = FaultManager(world)
    manager.trigger(FaultKind.SENSOR_STUCK, target="n1_pressure", value=-12.0)
    assert world.read_sensor("n1_pressure") == pytest.approx(-12.0)


def test_wrong_part_and_standing_faults(base_layout: Layout) -> None:
    world = make_world(base_layout)
    manager = FaultManager(world)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    place_nozzle_at(world, "f1")
    manager.trigger(FaultKind.WRONG_PART, target="f1")
    manager.trigger(FaultKind.PART_STANDING)
    result = engine.pick("n1", "f1")
    assert result.ok
    assert result.part_code == "WRONG"
    assert result.standing


def test_part_drop_fault(base_layout: Layout) -> None:
    world = make_world(base_layout)
    manager = FaultManager(world)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    place_nozzle_at(world, "f1")
    assert engine.pick("n1", "f1").ok
    manager.trigger(FaultKind.PART_DROP)
    world.start_move({"X": 100.0})
    world.clock.advance_by(5.0)
    world.update()
    assert world.nozzles["n1"].part is None


def test_fault_activation_is_logged(base_layout: Layout) -> None:
    world = make_world(base_layout)
    manager = FaultManager(world)
    manager.trigger(FaultKind.FEEDER_JAM, target="f1")
    assert any(event.category == "fault" for event in world.events.events)


def test_event_log_csv_export(base_layout: Layout, tmp_path: Path) -> None:
    world = make_world(base_layout)
    world.events.add(0.0, "state", "boot")
    world.events.add(1.25, "command", "M115")
    path = tmp_path / "events.csv"
    world.events.to_csv(path)
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["sim_time", "category", "message"]
    assert rows[1] == ["0.000000", "state", "boot"]
    assert rows[2] == ["1.250000", "command", "M115"]


def test_event_log_json_export(base_layout: Layout, tmp_path: Path) -> None:
    world = make_world(base_layout)
    world.events.add(2.5, "place", "R1 error 0.01 mm")
    path = tmp_path / "events.json"
    world.events.to_json(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data == [{"sim_time": 2.5, "category": "place", "message": "R1 error 0.01 mm"}]


def test_pick_and_place_are_logged(base_layout: Layout) -> None:
    world = make_world(base_layout)
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    place_nozzle_at(world, "f1")
    assert engine.pick("n1", "f1").ok
    world.axes["X"] = 150.0
    world.axes["Y"] = 150.0
    engine.place("n1", 150.0, 150.0, ref="R1")
    categories = [event.category for event in world.events.events]
    assert "pick" in categories
    assert "place" in categories
