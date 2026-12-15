"""pytest-qt tests for the integrated model generation dialog."""
from __future__ import annotations

import pytest
from pytestqt.qtbot import QtBot

from pnp_simlab.model.layout import Layout
from pnp_simlab.ui.main_window import MainWindow
from pnp_simlab.ui.model_gen_dialog import ModelGenDialog


@pytest.fixture()
def dialog(qtbot: QtBot) -> ModelGenDialog:
    widget = ModelGenDialog()
    qtbot.addWidget(widget)
    return widget


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> MainWindow:
    main = MainWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_dialog_builds(dialog: ModelGenDialog) -> None:
    assert dialog.group.currentText() == "ALL"
    assert dialog.check.isChecked()
    assert dialog.preview.isChecked()
    assert not dialog.zip.isChecked()
    assert not dialog.overlap.isChecked()


def test_build_args_default(dialog: ModelGenDialog) -> None:
    assert dialog.build_args() == ["--group", "ALL", "--check", "--preview"]


def test_build_args_model_id(dialog: ModelGenDialog) -> None:
    dialog.model.setText("head/nozzle_juki_503")
    assert dialog.build_args() == [
        "--only",
        "head/nozzle_juki_503",
        "--check",
        "--preview",
    ]


def test_build_args_overlap_only(dialog: ModelGenDialog) -> None:
    dialog.group.setCurrentText("G7")
    dialog.check.setChecked(False)
    dialog.preview.setChecked(False)
    dialog.overlap.setChecked(True)
    assert dialog.build_args() == ["--group", "G7", "--overlap"]


def test_finish_enables_run_and_emits(dialog: ModelGenDialog, qtbot: QtBot) -> None:
    dialog.run_button.setEnabled(False)
    with qtbot.waitSignal(dialog.generation_finished) as blocker:
        dialog._finish(0)
    assert blocker.args == [0]
    assert dialog.run_button.isEnabled()
    assert dialog.last_code == 0


def test_main_window_has_model_gen_action(window: MainWindow) -> None:
    assert window.action_models.text() == "Sinh mô hình 3D"


def test_main_window_opens_dialog(window: MainWindow) -> None:
    window.open_model_gen()
    assert window.model_gen is not None
    assert window.model_gen.isVisible()
    # Mở lần hai dùng lại cùng hộp thoại.
    first = window.model_gen
    window.open_model_gen()
    assert window.model_gen is first


def test_models_generated_error_sets_status(window: MainWindow) -> None:
    window._models_generated(1)
    assert "lỗi" in window.status_label.text()
