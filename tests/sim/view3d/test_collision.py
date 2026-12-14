"""Tests of the V08 collision checker."""
from __future__ import annotations

from pathlib import Path

from pnp_simlab.engine.events import EventLog
from pnp_simlab.model.layout import Layout
from pnp_simlab.view3d.builder import build_scene
from pnp_simlab.view3d.collision import (
    Box3D,
    CollisionChecker,
    head_volume,
    obstacles_from_graph,
    report_collision,
)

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
