"""Tests of touch sizing, the large-font option and the stored UI preferences."""
from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication, QLineEdit, QPushButton
from pytestqt.qtbot import QtBot

from pnp_app.prefs import LARGE_FONT_SCALE, UiPrefs, load_prefs, prefs_path, save_prefs
from pnp_app.ui.touch import TOUCH_MIN_PX, is_touch_friendly
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout
from pnp_studio.ui.theme import build_stylesheet, current_font_scale


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_prefs_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "p.yaml"
    save_prefs(UiPrefs(dark_theme=True, large_font=True, operator_name="An"), path)
    prefs = load_prefs(path)
    assert prefs.dark_theme and prefs.large_font
    assert prefs.operator_name == "An"
    assert prefs.font_scale == LARGE_FONT_SCALE


def test_prefs_broken_file_gives_defaults(tmp_path: Path) -> None:
    path = tmp_path / "p.yaml"
    path.write_text("[: not yaml", encoding="utf-8")
    assert load_prefs(path) == UiPrefs()
    path.write_text("maintenance_warn_ratio: 7\n", encoding="utf-8")
    assert load_prefs(path).maintenance_warn_ratio == UiPrefs().maintenance_warn_ratio


def test_operator_page_buttons_are_touch_sized(window: UnifiedWindow) -> None:
    for page in window.operator_pages():
        for widget in page.findChildren(QPushButton) + page.findChildren(QLineEdit):
            if widget.parentWidget() is not None and widget.parentWidget().objectName() == (
                "qt_scrollarea_viewport"
            ):
                continue
            assert is_touch_friendly(widget), (page, widget.text())
    assert window.run_page.btn_run.minimumHeight() >= TOUCH_MIN_PX


def test_large_font_is_applied_and_saved(window: UnifiedWindow) -> None:
    app = QApplication.instance()
    assert app is not None
    window.font_button.click()
    assert window.prefs.large_font
    assert current_font_scale() == LARGE_FONT_SCALE
    assert "font-size: 16px" in app.styleSheet()
    assert load_prefs(prefs_path()).large_font
    window.font_button.click()
    assert current_font_scale() == 1.0


def test_large_font_restored_on_start(qtbot: QtBot, base_layout: Layout) -> None:
    save_prefs(UiPrefs(large_font=True))
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    assert main.font_button.isChecked()
    assert current_font_scale() == LARGE_FONT_SCALE


def test_stylesheet_scales_sidebar_font() -> None:
    assert "font-size: 14px" in build_stylesheet()
    assert "font-size: 18px" in build_stylesheet(font_scale=1.25)
