"""Tests of the collision check wired into the 3D view."""
from __future__ import annotations

from pathlib import Path

import pytest

from pnp_simlab.engine.world import PlacementResult
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_simlab.ui.view3d_widget import View3DWidget

LAYOUT_PATH = Path(__file__).resolve().parents[3] / "simlab_layouts" / "co_ban_2_nozzle.yaml"


@pytest.fixture()
def widget(qtbot: object) -> View3DWidget:
    view = View3DWidget(Layout.load(LAYOUT_PATH))
    qtbot.addWidget(view)  # type: ignore[attr-defined]
    return view


def _collision_events(world: object) -> list[object]:
    return [event for event in world.events.events if event.category == "collision"]


def test_update_from_world_reports_collision(widget: View3DWidget) -> None:
    context = SimContext(Layout.load(LAYOUT_PATH))
    world = context.world
    widget.update_from_world(world)
    world.axes["X"] = 40.0
    world.axes["Y"] = 340.0
    world.axes["Z1"] = -15.0
    world.axes["Z2"] = -15.0
    widget.update_from_world(world)
    events = _collision_events(world)
    assert events
    assert "f1" in events[0].message
    widget.update_from_world(world)
    assert len(_collision_events(world)) == len(events)


def test_z_only_move_does_not_report_collision(widget: View3DWidget) -> None:
    context = SimContext(Layout.load(LAYOUT_PATH))
    world = context.world
    world.axes["X"] = 50.0
    world.axes["Y"] = 395.0
    widget.update_from_world(world)
    world.axes["Z1"] = -30.0
    world.axes["Z2"] = -30.0
    widget.update_from_world(world)
    assert not _collision_events(world)


def test_placed_parts_actor_created(widget: View3DWidget) -> None:
    context = SimContext(Layout.load(LAYOUT_PATH))
    world = context.world
    world.placements.append(
        PlacementResult(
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
    )
    widget.update_from_world(world)
    assert "placed_parts" in widget._actors
    assert widget._actors["placed_parts"][0].visibility


def test_placed_parts_hidden_when_placements_cleared(widget: View3DWidget) -> None:
    context = SimContext(Layout.load(LAYOUT_PATH))
    world = context.world
    world.placements.append(
        PlacementResult(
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
    )
    widget.update_from_world(world)
    world.placements.clear()
    widget.update_from_world(world)
    assert not widget._actors["placed_parts"][0].visibility
