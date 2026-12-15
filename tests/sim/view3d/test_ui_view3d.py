"""Tests of the V09 3D tab: actors, view presets and selection sync."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from pnp_simlab.model.layout import Layout
from pnp_simlab.ui.main_window import MainWindow
from pnp_simlab.ui.view3d_widget import View3DWidget

LAYOUT_PATH = Path(__file__).resolve().parents[3] / "simlab_layouts" / "co_ban_2_nozzle.yaml"


@pytest.fixture()
def layout() -> Layout:
    return Layout.load(LAYOUT_PATH)


@pytest.fixture()
def widget(qtbot: object, layout: Layout) -> View3DWidget:
    view = View3DWidget(layout)
    qtbot.addWidget(view)  # type: ignore[attr-defined]
    return view


def test_widget_has_actors(widget: View3DWidget) -> None:
    assert len(widget.plotter.renderer.actors) > 0
    assert "head" in widget._actors
    assert "f1" in widget._actors


def test_view_presets_change_camera(widget: View3DWidget) -> None:
    widget.set_view("top")
    top = widget.plotter.camera.position
    widget.set_view("right")
    right = widget.plotter.camera.position
    assert top[2] > top[0] and top[2] > top[1]
    assert right[0] > right[1] and right[0] > right[2]


def test_follow_and_camera_presets(widget: View3DWidget) -> None:
    widget.set_view("follow")
    head = widget.graph.world_matrix("head")[:3, 3]
    position = np.array(widget.plotter.camera.position)
    assert abs(position[0] - head[0]) < 1.0
    widget.set_view("cam_top")
    assert widget.plotter.camera.position[2] > 0.0
    widget.set_view("cam_bottom")
    assert widget.plotter.camera.position[2] < 1.0


def test_layer_visibility(widget: View3DWidget) -> None:
    widget.set_layer_visible(widget.graph.node("f1").layer, False)
    assert all(not actor.visibility for actor in widget._actors["f1"])
    widget.set_layer_visible(widget.graph.node("f1").layer, True)
    assert all(actor.visibility for actor in widget._actors["f1"])


def test_select_component_highlights(widget: View3DWidget) -> None:
    widget.select_component("head")
    assert widget._selected == "head"
    assert all(actor.prop.show_edges for actor in widget._actors["head"])
    assert all(
        actor.prop.edge_color == (1.0, 0.9, 0.2) for actor in widget._actors["head"]
    )
    widget.select_component(None)
    assert all(
        actor.prop.edge_color == (0.0, 0.0, 0.0) for actor in widget._actors["head"]
    )


def test_main_window_has_3d_tab(qtbot: object, layout: Layout) -> None:
    window = MainWindow(layout)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    titles = [window.center_tabs.tabText(i) for i in range(window.center_tabs.count())]
    assert "3D" in titles
    assert window.center_tabs.currentWidget() is window.view


def test_selection_syncs_between_2d_and_3d(qtbot: object, layout: Layout) -> None:
    window = MainWindow(layout)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    window.view3d.component_selected.emit("f1")
    selected = [
        getattr(item, "component", None)
        for item in window.scene.selectedItems()
    ]
    assert any(component is not None and component.id == "f1" for component in selected)
    assert window.view3d._selected == "f1"


def test_mesh_pick_selects_component(qtbot: object, widget: View3DWidget) -> None:
    actor = widget._actors["f1"][0]
    with qtbot.waitSignal(widget.component_selected) as blocker:  # type: ignore[attr-defined]
        widget._on_mesh_picked(actor)
    assert blocker.args == ["f1"]
    assert widget._selected == "f1"
    assert all(actor.prop.show_edges for actor in widget._actors["f1"])


class _FakeInteractor:
    """Minimal stand-in for the VTK interactor in click tests."""

    def __init__(self, position: tuple[int, int]) -> None:
        self.position = position

    def GetEventPosition(self) -> tuple[int, int]:
        return self.position


def test_click_selects_component_without_drag(
    qtbot: object, widget: View3DWidget, monkeypatch: pytest.MonkeyPatch
) -> None:
    actor = widget._actors["f1"][0]
    monkeypatch.setattr(widget, "_pick_actor_at", lambda x, y: actor)
    widget._on_pick_press(_FakeInteractor((100, 100)), "LeftButtonPressEvent")
    with qtbot.waitSignal(widget.component_selected) as blocker:  # type: ignore[attr-defined]
        widget._on_pick_release(_FakeInteractor((101, 100)), "LeftButtonReleaseEvent")
    assert blocker.args == ["f1"]
    assert widget._selected == "f1"


def test_drag_does_not_select_component(
    widget: View3DWidget, monkeypatch: pytest.MonkeyPatch
) -> None:
    actor = widget._actors["f1"][0]
    monkeypatch.setattr(widget, "_pick_actor_at", lambda x, y: actor)
    widget._on_pick_press(_FakeInteractor((100, 100)), "LeftButtonPressEvent")
    widget._on_pick_release(_FakeInteractor((150, 100)), "LeftButtonReleaseEvent")
    assert widget._selected is None


def test_release_without_press_does_nothing(widget: View3DWidget) -> None:
    widget._on_pick_release(_FakeInteractor((100, 100)), "LeftButtonReleaseEvent")
    assert widget._selected is None


def test_mesh_pick_ignores_unknown_actor(widget: View3DWidget) -> None:
    widget._on_mesh_picked(object())
    assert widget._selected is None


def test_measure_mode_switches_picking(widget: View3DWidget) -> None:
    widget.set_measure_mode(True)
    assert widget._measure_enabled
    widget.set_measure_mode(False)
    assert not widget._measure_enabled


def test_rebuild_reapplies_lod_and_picking(widget: View3DWidget, layout: Layout) -> None:
    widget.set_lod(0)
    widget.rebuild(layout)
    assert widget.lod == 0
    assert widget._actors["f1"][0].mapper.dataset.n_points == 8
    if widget.plotter.iren is not None:
        assert widget._pick_press_observer is not None
        assert widget._pick_release_observer is not None


def test_main_window_animates_view3d(qtbot: object, layout: Layout) -> None:
    window = MainWindow(layout)
    qtbot.addWidget(window)  # type: ignore[attr-defined]
    world = window.context.world
    world.axes["X"] = 30.0
    window._update_view3d()
    head = window.view3d.graph.world_matrix("head")[:3, 3]
    assert head[0] == pytest.approx(30.0, abs=0.01)
