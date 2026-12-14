"""pytest-qt tests for the SimLab canvas, palette and property editor."""
from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtCore import QPointF
from pytestqt.qtbot import QtBot

from pnp_simlab.model.components import TapeFeeder
from pnp_simlab.model.layout import Layout
from pnp_simlab.ui.items import MoveCommand, SetPropertyCommand
from pnp_simlab.ui.main_window import MainWindow


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> MainWindow:
    main = MainWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_drop_feeder_onto_canvas(window: MainWindow) -> None:
    item = window.scene.drop_component("tape_feeder", 60.0, 340.0)
    assert isinstance(item.component, TapeFeeder)
    assert window.scene.layout.get(item.component.id) is item.component
    assert item.component.x_mm == pytest.approx(60.0)
    assert item.component.y_mm == pytest.approx(340.0)


def test_drop_is_undoable(window: MainWindow) -> None:
    before = len(window.scene.layout.components)
    item = window.scene.drop_component("strip_feeder", 60.0, 340.0)
    component_id = item.component.id
    assert len(window.scene.layout.components) == before + 1
    window.scene.undo_stack.undo()
    assert len(window.scene.layout.components) == before
    assert window.scene.layout.get(component_id) is None
    window.scene.undo_stack.redo()
    assert window.scene.layout.get(component_id) is not None


def test_drag_updates_model_and_undoes(window: MainWindow) -> None:
    item = window.scene.item_for("f1")
    assert item is not None
    old = QPointF(item.pos())
    window.scene.undo_stack.push(MoveCommand(item, old, QPointF(80.0, 350.0)))
    assert item.component.x_mm == pytest.approx(80.0)
    assert item.component.y_mm == pytest.approx(350.0)
    window.scene.undo_stack.undo()
    assert item.component.x_mm == pytest.approx(old.x())
    assert item.component.y_mm == pytest.approx(old.y())


def test_snap_to_grid(window: MainWindow) -> None:
    window.scene.snap_mm = 5.0
    item = window.scene.item_for("f1")
    assert item is not None
    item.setPos(63.7, 341.2)
    assert item.component.x_mm == pytest.approx(65.0)
    assert item.component.y_mm == pytest.approx(340.0)


def test_property_edit_is_undoable(window: MainWindow) -> None:
    feeder = window.scene.layout.get("f1")
    assert isinstance(feeder, TapeFeeder)
    window.properties.set_component(feeder)
    window.scene.undo_stack.push(
        SetPropertyCommand(feeder, "count", feeder.count, 500, window.properties.changed.emit)
    )
    assert feeder.count == 500
    window.scene.undo_stack.undo()
    assert feeder.count == 1000
    window.scene.undo_stack.redo()
    assert feeder.count == 500


def test_property_editor_shows_fields(window: MainWindow) -> None:
    feeder = window.scene.layout.get("f1")
    assert isinstance(feeder, TapeFeeder)
    window.properties.set_component(feeder)
    assert "count" in window.properties._editors
    assert "width_mm" in window.properties._editors


def test_save_and_open_roundtrip(window: MainWindow, tmp_path: Path) -> None:
    path = tmp_path / "layout.yaml"
    window.scene.layout.save(path)
    loaded = Layout.load(path)
    assert loaded == window.scene.layout
    window.scene.set_layout(loaded)
    assert window.scene.item_for("f1") is not None


def test_validation_panel_lists_issues(window: MainWindow) -> None:
    window.scene.drop_component("strip_feeder", 60.0, 340.0)
    window.scene.drop_component("strip_feeder", 65.0, 345.0)
    window._revalidate()
    assert window.issues.count() > 0


def test_selection_updates_property_editor(window: MainWindow) -> None:
    item = window.scene.item_for("f1")
    assert item is not None
    item.setSelected(True)
    assert window.properties._component is item.component
