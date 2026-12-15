"""Tests of the V08 collision checker."""
from __future__ import annotations

from pathlib import Path

import pytest
import pyvista as pv

from pnp_simlab.engine.events import EventLog
from pnp_simlab.engine.world import PlacementResult
from pnp_simlab.model.components import NozzleChanger
from pnp_simlab.model.layout import Layout
from pnp_simlab.view3d.builder import build_scene
from pnp_simlab.view3d.collision import (
    HEAD_TOP_MARGIN_MM,
    TIP_MARGIN_MM,
    Box3D,
    CollisionChecker,
    head_volume,
    head_z_range,
    obstacles_from_graph,
    placement_obstacles,
    report_collision,
)
from pnp_simlab.view3d.scene import PLACED_NODE, Layer

LAYOUT_PATH = Path(__file__).resolve().parents[3] / "simlab_layouts" / "co_ban_2_nozzle.yaml"


def test_box_intersection() -> None:
    a = Box3D(0.0, 0.0, 0.0, 10.0, 10.0, 10.0)
    b = Box3D(5.0, 5.0, 5.0, 15.0, 15.0, 15.0)
    c = Box3D(20.0, 20.0, 20.0, 30.0, 30.0, 30.0)
    assert a.intersects(b)
    assert not a.intersects(c)


def test_head_volume_bounds() -> None:
    volume = head_volume(100.0, 50.0, 0.0, 120.0, half_width_mm=10.0, half_depth_mm=5.0)
    assert volume == Box3D(90.0, 45.0, 0.0, 110.0, 55.0, 120.0)


def test_check_hit_and_miss() -> None:
    obstacle = Box3D(90.0, 40.0, 0.0, 110.0, 60.0, 40.0)
    checker = CollisionChecker([("feeder", obstacle)])
    assert checker.check(head_volume(100.0, 50.0, 0.0, 120.0)) == ["feeder"]
    assert checker.check(head_volume(300.0, 300.0, 0.0, 120.0)) == []


def test_sweep_detects_before_moving() -> None:
    obstacle = Box3D(90.0, 40.0, 0.0, 110.0, 60.0, 40.0)
    checker = CollisionChecker([("feeder", obstacle)])
    hits = checker.sweep((0.0, 50.0), (200.0, 50.0), 0.0, 120.0)
    assert hits == ["feeder"]
    assert checker.sweep((0.0, 300.0), (200.0, 300.0), 0.0, 120.0) == []


def test_sweep_clear_when_high_above_obstacle() -> None:
    obstacle = Box3D(90.0, 40.0, 0.0, 110.0, 60.0, 40.0)
    checker = CollisionChecker([("feeder", obstacle)])
    assert checker.sweep((0.0, 50.0), (200.0, 50.0), 60.0, 120.0) == []


def test_obstacles_from_sample_layout() -> None:
    graph = build_scene(Layout.load(LAYOUT_PATH))
    obstacles = obstacles_from_graph(graph)
    names = {name for name, _box in obstacles}
    assert "f1" in names
    assert "table" in names
    feeder_box = next(box for name, box in obstacles if name == "f1")
    assert feeder_box.x0 <= 40.0 <= feeder_box.x1
    assert feeder_box.y0 <= 340.0 <= feeder_box.y1


def test_report_collision_writes_event() -> None:
    events = EventLog()
    report_collision(events, 1.5, ["f1"])
    assert len(events.events) == 1
    assert events.events[0].category == "collision"
    assert "f1" in events.events[0].message
    report_collision(events, 2.0, [])
    assert len(events.events) == 1


def test_checker_with_sample_layout_obstacles() -> None:
    graph = build_scene(Layout.load(LAYOUT_PATH))
    checker = CollisionChecker(obstacles_from_graph(graph))
    hits = checker.check(head_volume(40.0, 340.0, 0.0, 120.0))
    assert "f1" in hits
    assert checker.check(head_volume(250.0, 250.0, 200.0, 300.0)) == []


def test_obstacles_exclude_moving_nodes() -> None:
    graph = build_scene(Layout.load(LAYOUT_PATH))
    names = {name for name, _box in obstacles_from_graph(graph)}
    assert {"f1", "table", "cam_bottom"} <= names
    assert names.isdisjoint({"head", "z1", "z2", "rotate_a", "nozzle_tip_1", "cam_top"})


def test_obstacles_exclude_placed_parts() -> None:
    graph = build_scene(Layout.load(LAYOUT_PATH))
    graph.add_node(PLACED_NODE, parent="base", layer=Layer.PCB)
    graph.add_mesh(
        PLACED_NODE, pv.Box(bounds=(0.0, 200.0, 0.0, 150.0, 0.0, 2.0)), "fr4"
    )
    names = {name for name, _box in obstacles_from_graph(graph)}
    assert PLACED_NODE not in names


def test_obstacles_include_fixed_head_layer_node() -> None:
    layout = Layout.load(LAYOUT_PATH)
    layout.components.append(NozzleChanger(id="changer", x_mm=300.0, y_mm=300.0))
    graph = build_scene(layout)
    names = {name for name, _box in obstacles_from_graph(graph)}
    assert "changer" in names


def test_head_z_range_covers_tip_and_camera() -> None:
    graph = build_scene(Layout.load(LAYOUT_PATH))
    z_min, z_max = head_z_range(graph)
    assert z_min == pytest.approx(52.0 - TIP_MARGIN_MM)
    assert z_max == pytest.approx(120.0 + HEAD_TOP_MARGIN_MM)


def test_placement_obstacles_use_package_size() -> None:
    placement = PlacementResult(
        ref="R1",
        part_code="R0603",
        target_x_mm=10.0,
        target_y_mm=20.0,
        actual_x_mm=10.1,
        actual_y_mm=20.2,
        error_mm=0.22,
        standing=False,
        sim_time=1.0,
    )
    obstacles = placement_obstacles([placement])
    assert len(obstacles) == 1
    name, box = obstacles[0]
    assert name == "R1"
    assert box.x0 <= 10.1 <= box.x1
    assert box.y0 <= 20.2 <= box.y1
    assert box.z1 - box.z0 == pytest.approx(0.8)
