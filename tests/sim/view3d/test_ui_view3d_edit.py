"""Tests of editing in the 3D view: drag, drop from the palette, coordinates, undo."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
import vtk
from PyQt6.QtCore import QPointF
from pytestqt.qtbot import QtBot

from pnp_simlab.model.layout import Layout
from pnp_simlab.ui.canvas import MIME_TYPE
from pnp_simlab.ui.simlab_page import SimLabPage
from pnp_simlab.ui.view3d_widget import View3DWidget, ray_plane_xy

LAYOUT_PATH = Path(__file__).resolve().parents[3] / "simlab_layouts" / "co_ban_2_nozzle.yaml"


@pytest.fixture()
def layout() -> Layout:
    return Layout.load(LAYOUT_PATH)


@pytest.fixture()
def widget(qtbot: QtBot, layout: Layout) -> View3DWidget:
    view = View3DWidget(layout)
    qtbot.addWidget(view)
    return view


def _feeder(layout: Layout) -> tuple[str, float, float]:
    component = next(c for c in layout.components if c.id == "f1")
    return component.id, component.x_mm, component.y_mm


def test_rebuild_keep_view_keeps_camera_and_selection(widget: View3DWidget, layout: Layout) -> None:
    widget.set_view("top")
    widget.select_component("f1")
    camera = widget.plotter.camera_position
    widget.rebuild(layout, keep_view=True)
    assert widget.plotter.camera_position == camera
    assert widget._selected == "f1"
    assert all(actor.prop.show_edges for actor in widget._actors["f1"])


def test_plain_rebuild_resets_the_view(widget: View3DWidget, layout: Layout) -> None:
    widget.select_component("f1")
    widget.rebuild(layout)
    assert widget._selected is None


def test_ray_plane_math() -> None:
    # Looking straight down: the ray hits the table right under the camera.
    assert ray_plane_xy((10.0, 20.0, 500.0), (10.0, 20.0, -500.0)) == (10.0, 20.0)
    # A slanted ray from (0, 0, 100) to (100, 50, -100) crosses Z=0 half way.
    assert ray_plane_xy((0.0, 0.0, 100.0), (100.0, 50.0, -100.0)) == (50.0, 25.0)
    # A raised plane.
    assert ray_plane_xy((0.0, 0.0, 100.0), (0.0, 0.0, -100.0), 40.0) == (0.0, 0.0)
    # A ray parallel to the table never hits it.
    assert ray_plane_xy((0.0, 0.0, 5.0), (10.0, 10.0, 5.0)) is None


def test_screen_to_plane_round_trip(widget: View3DWidget) -> None:
    widget.set_view("top")
    renderer = widget.plotter.renderer
    if renderer.GetSize() == (0, 0):
        pytest.skip("offscreen VTK window has no size, so display coordinates are degenerate")
    coord = vtk.vtkCoordinate()
    coord.SetCoordinateSystemToWorld()
    coord.SetValue(120.0, 80.0, 0.0)
    display = coord.GetComputedDisplayValue(renderer)
    plane = widget.screen_to_plane(int(display[0]), int(display[1]))
    assert plane is not None
    assert plane[0] == pytest.approx(120.0, abs=2.0)
    assert plane[1] == pytest.approx(80.0, abs=2.0)


def test_coordinate_boxes_follow_selection(widget: View3DWidget, layout: Layout) -> None:
    assert not widget.x_spin.isEnabled()
    widget.select_component("f1")
    _id, x, y = _feeder(layout)
    assert widget.x_spin.isEnabled()
    assert widget.x_spin.value() == pytest.approx(x)
    assert widget.y_spin.value() == pytest.approx(y)
    widget.select_component("frame_post_lb")  # machine frame, not a layout component
    assert not widget.x_spin.isEnabled()


def test_editing_coordinates_emits(qtbot: QtBot, widget: View3DWidget) -> None:
    widget.select_component("f1")
    with qtbot.waitSignal(widget.coordinates_edited) as blocker:
        widget.x_spin.setValue(123.45)
    assert blocker.args[0] == "f1"
    assert blocker.args[1] == pytest.approx(123.45)


def test_drag_moves_with_snap_and_commits_on_release(
    qtbot: QtBot, widget: View3DWidget, layout: Layout, monkeypatch: pytest.MonkeyPatch
) -> None:
    _id, x, y = _feeder(layout)
    actor = widget._actors["f1"][0]
    monkeypatch.setattr(widget, "_pick_actor_at", lambda px, py: actor)
    points = iter([(100.0, 100.0), (110.4, 95.6)])
    monkeypatch.setattr(widget, "screen_to_plane", lambda px, py, z=0.0: next(points))
    assert widget.begin_drag(1, 1)
    widget.drag_to(2, 2)
    assert widget.x_spin.value() == pytest.approx(round(x + 10.4))
    assert widget.y_spin.value() == pytest.approx(round(y - 4.4))
    with qtbot.waitSignal(widget.component_moved) as blocker:
        widget.end_drag()
    assert blocker.args[0] == "f1"
    assert blocker.args[1] == pytest.approx(round(x + 10.4))
    assert blocker.args[2] == pytest.approx(round(y - 4.4))


def test_drag_without_movement_emits_nothing(
    widget: View3DWidget, monkeypatch: pytest.MonkeyPatch
) -> None:
    actor = widget._actors["f1"][0]
    monkeypatch.setattr(widget, "_pick_actor_at", lambda px, py: actor)
    monkeypatch.setattr(widget, "screen_to_plane", lambda px, py, z=0.0: (5.0, 5.0))
    moved: list[tuple[str, float, float]] = []
    widget.component_moved.connect(lambda i, a, b: moved.append((i, a, b)))
    assert widget.begin_drag(1, 1)
    widget.drag_to(1, 1)
    widget.end_drag()
    assert moved == []


def test_drag_ignores_machine_parts_and_empty_space(
    widget: View3DWidget, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(widget, "_pick_actor_at", lambda px, py: None)
    assert not widget.begin_drag(1, 1)
    head_actor = widget._actors["frame_post_lb"][0]
    monkeypatch.setattr(widget, "_pick_actor_at", lambda px, py: head_actor)
    assert not widget.begin_drag(1, 1)


def test_move_mode_and_measure_mode_exclude_each_other(widget: View3DWidget) -> None:
    widget.measure_button.setChecked(True)
    widget.move_button.setChecked(True)
    assert not widget.measure_button.isChecked()
    widget.measure_button.setChecked(True)
    assert not widget.move_button.isChecked()


def test_palette_drop_emits_snapped_position(
    qtbot: QtBot, widget: View3DWidget, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(widget, "screen_to_plane", lambda px, py, z=0.0: (150.4, 90.6))
    mime = SimpleNamespace(data=lambda _fmt: b"tape_feeder")
    event = SimpleNamespace(
        mimeData=lambda: mime,
        position=lambda: QPointF(10.0, 10.0),
        acceptProposedAction=lambda: None,
    )
    with qtbot.waitSignal(widget.component_dropped) as blocker:
        widget._handle_drop(event)
    assert blocker.args == ["tape_feeder", 150.0, 91.0]
    assert MIME_TYPE == "application/x-pnp-component"


@pytest.fixture()
def page(qtbot: QtBot, layout: Layout) -> SimLabPage:
    simlab = SimLabPage(layout)
    qtbot.addWidget(simlab)
    return simlab


def test_move_from_3d_updates_model_and_2d_item_with_undo(page: SimLabPage) -> None:
    component = next(c for c in page.scene.layout.components if c.id == "f1")
    old = (component.x_mm, component.y_mm)
    page.view3d.component_moved.emit("f1", 77.25, 33.5)
    item = page.scene.item_for("f1")
    assert item is not None
    assert (component.x_mm, component.y_mm) == (77.25, 33.5)
    assert (item.pos().x(), item.pos().y()) == (77.25, 33.5)
    page.scene.undo_stack.undo()
    assert (component.x_mm, component.y_mm) == old
    assert (item.pos().x(), item.pos().y()) == old


def test_typed_coordinates_are_exact_and_undoable(page: SimLabPage) -> None:
    page.view3d.coordinates_edited.emit("f1", 12.345, 6.789)
    component = next(c for c in page.scene.layout.components if c.id == "f1")
    assert (component.x_mm, component.y_mm) == (12.345, 6.789)
    page.scene.undo_stack.undo()
    assert (component.x_mm, component.y_mm) != (12.345, 6.789)


def test_drop_in_3d_adds_and_selects_component(page: SimLabPage) -> None:
    before = len(page.scene.layout.components)
    page.view3d.component_dropped.emit("reject_bin", 200.0, 150.0)
    assert len(page.scene.layout.components) == before + 1
    added = page.scene.layout.components[-1]
    assert added.kind == "reject_bin"
    assert (added.x_mm, added.y_mm) == (200.0, 150.0)
    assert page.view3d._selected == added.id
    page.scene.undo_stack.undo()
    assert len(page.scene.layout.components) == before


def test_edit_rebuilds_3d_without_losing_the_camera(
    qtbot: QtBot, page: SimLabPage
) -> None:
    page.view3d.set_view("top")
    camera = page.view3d.plotter.camera_position
    page.view3d.component_moved.emit("f1", 90.0, 40.0)
    qtbot.wait(600)
    assert "f1" in page.view3d._actors
    assert page.view3d.plotter.camera_position == camera
    assert page.view3d._positions["f1"] == (90.0, 40.0)
