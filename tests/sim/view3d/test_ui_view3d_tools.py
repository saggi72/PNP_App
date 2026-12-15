"""Tests of the V10 3D interaction: transparency, section, measure, trails, fps, LOD."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import pyvista as pv

from pnp_simlab.model.layout import Layout
from pnp_simlab.ui.view3d_widget import LOD_SAMPLES, View3DWidget, measure_distance
from pnp_simlab.view3d.scene import Layer

LAYOUT_PATH = Path(__file__).resolve().parents[3] / "simlab_layouts" / "co_ban_2_nozzle.yaml"


@pytest.fixture()
def widget(qtbot: object) -> View3DWidget:
    view = View3DWidget(Layout.load(LAYOUT_PATH))
    qtbot.addWidget(view)  # type: ignore[attr-defined]
    return view


def test_measure_distance() -> None:
    assert measure_distance((0.0, 0.0, 0.0), (3.0, 4.0, 0.0)) == pytest.approx(5.0)
    assert measure_distance((1.0, 1.0, 1.0), (1.0, 1.0, 1.0)) == 0.0


def test_measure_click_updates_label(widget: View3DWidget) -> None:
    widget._on_measure_point((0.0, 0.0, 0.0))
    widget._on_measure_point((0.0, 10.0, 0.0))
    assert "10.000 mm" in widget.measure_label.text()


def test_section_plane_applies_and_clears(widget: View3DWidget) -> None:
    widget.set_section_enabled(True)
    mapper = widget._actors["head"][0].mapper
    assert mapper.GetNumberOfClippingPlanes() == 1
    widget.set_section_enabled(False)
    assert mapper.GetNumberOfClippingPlanes() == 0


def test_section_axis_and_fraction(widget: View3DWidget) -> None:
    widget.set_section_axis("X")
    widget.set_section_fraction(25)
    widget.set_section_enabled(True)
    assert widget._section_axis == "X"
    assert widget._section_fraction == pytest.approx(0.25)


def test_cover_transparency(widget: View3DWidget) -> None:
    cover = pv.Cube()
    actor = widget.plotter.add_mesh(cover, name="cover_test")
    widget.graph.add_node("cover_test", parent="base", layer=Layer.COVER)
    widget._actors["cover_test"] = [actor]
    assert widget.set_cover_transparent(True) == 1
    assert actor.prop.opacity == pytest.approx(0.25)
    widget.set_cover_transparent(False)
    assert actor.prop.opacity == pytest.approx(1.0)


def test_trails_accumulate_and_clear(widget: View3DWidget) -> None:
    for step in range(5):
        widget.add_trail_point(1, float(step * 10), 0.0, 100.0)
    assert len(widget._trails[1]) == 5
    assert 1 in widget._trail_actors
    widget.clear_trails()
    assert widget._trails[1] == []
    assert 1 not in widget._trail_actors


def test_fps_and_auto_lod(widget: View3DWidget) -> None:
    widget.fps = 10.0
    widget.set_lod(2)
    for _ in range(LOD_SAMPLES):
        widget._auto_lod()
    assert widget.lod == 0
    widget._last_lod_change = 0.0  # bỏ qua thời gian chờ chống nhấp nháy
    widget.fps = 60.0
    for _ in range(LOD_SAMPLES):
        widget._auto_lod()
    assert widget.lod == 2


def test_auto_lod_needs_stable_fps(widget: View3DWidget) -> None:
    """Một khung hình chậm không được đổi LOD — tránh mô hình nhấp nháy."""
    widget.set_lod(2)
    widget.fps = 10.0
    widget._auto_lod()
    assert widget.lod == 2
    widget.fps = 60.0
    widget._auto_lod()
    assert widget.lod == 2


def test_trail_updates_in_place(widget: View3DWidget) -> None:
    """Vệt đường đi cập nhật dataset tại chỗ, không xóa/tạo lại actor mỗi khung."""
    widget.add_trail_point(1, 0.0, 0.0, 100.0)
    widget.add_trail_point(1, 10.0, 0.0, 100.0)
    actor = widget._trail_actors[1]
    widget.add_trail_point(1, 20.0, 0.0, 100.0)
    assert widget._trail_actors[1] is actor
    assert actor.mapper.dataset.n_points == 3


def test_trail_ignores_tiny_moves(widget: View3DWidget) -> None:
    widget.add_trail_point(1, 0.0, 0.0, 100.0)
    widget.add_trail_point(1, 0.1, 0.0, 100.0)
    assert len(widget._trails[1]) == 1


def test_set_lod_clamps(widget: View3DWidget) -> None:
    widget.set_lod(5)
    assert widget.lod == 2
    widget.set_lod(-1)
    assert widget.lod == 0


def test_lod_zero_swaps_to_bounding_boxes(widget: View3DWidget) -> None:
    actor = widget._actors["f1"][0]
    original = widget._actor_meshes[actor]
    widget.set_lod(0)
    box = actor.mapper.dataset
    assert box.n_points == 8
    assert np.allclose(box.bounds, original.bounds)
    widget.set_lod(1)
    assert actor.mapper.dataset is original


def test_lod_two_shows_detail_meshes(widget: View3DWidget) -> None:
    detail = [actor for actor, level in widget._actor_detail.items() if level == 2]
    assert detail
    widget.set_lod(1)
    assert all(not actor.visibility for actor in detail)
    widget.set_lod(2)
    assert all(actor.visibility for actor in detail)


def test_lod_keeps_selection_highlight(widget: View3DWidget) -> None:
    widget.select_component("head")
    widget.set_lod(0)
    assert all(actor.prop.show_edges for actor in widget._actors["head"])
    widget.select_component(None)
    assert all(not actor.prop.show_edges for actor in widget._actors["head"])


def test_update_from_world_animates(qtbot: object) -> None:
    from pnp_simlab.servers.line_server import SimContext

    layout = Layout.load(LAYOUT_PATH)
    context = SimContext(layout)
    world = context.world
    world.axes["X"] = 50.0
    world.axes["Y"] = 25.0
    view = View3DWidget(layout)
    qtbot.addWidget(view)  # type: ignore[attr-defined]
    view.update_from_world(world)
    head = view.graph.world_matrix("head")[:3, 3]
    assert np.allclose(head[:2], [50.0, 25.0], atol=0.01)
    assert view.fps > 0.0
