"""Tests of the dark theme: palette, switch, persistence and contrast of status colours."""
from __future__ import annotations

import pytest
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from pnp_app.prefs import UiPrefs, load_prefs, save_prefs
from pnp_app.ui.labels import STATE_COLORS, TEXT_STATUS_COLORS
from pnp_app.ui.run_page import CHIPS, STEP_KINDS, step_color
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout
from pnp_studio.ui.theme import DARK, LIGHT, build_stylesheet, current_palette


def _luminance(color: str) -> float:
    def channel(value: int) -> float:
        c = value / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    q = QColor(color)
    return 0.2126 * channel(q.red()) + 0.7152 * channel(q.green()) + 0.0722 * channel(q.blue())


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_palettes_have_readable_text() -> None:
    for palette in (LIGHT, DARK):
        assert contrast(palette.text, palette.bg) >= 7.0
        assert contrast(palette.text, palette.surface) >= 7.0
        assert contrast(palette.muted, palette.surface) >= 4.5


def test_status_text_colours_contrast_on_both_themes() -> None:
    for palette in (LIGHT, DARK):
        for color in TEXT_STATUS_COLORS[palette.name].values():
            assert contrast(color, palette.surface) >= 4.5, (palette.name, color)


def test_chips_keep_large_text_contrast() -> None:
    for color in list(STATE_COLORS.values()) + [c for _t, c in CHIPS.values()]:
        assert contrast("#ffffff", color) >= 3.0, color


def test_step_colour_follows_theme() -> None:
    assert step_color("done", "light") != step_color("done", "dark")
    assert set(STEP_KINDS) >= {"pending", "running", "done", "error", "skipped"}


def test_dark_stylesheet_uses_dark_colours() -> None:
    sheet = build_stylesheet(DARK)
    assert DARK.bg in sheet and LIGHT.bg not in sheet


def test_theme_switch_applies_and_saves(window: UnifiedWindow) -> None:
    app = QApplication.instance()
    assert app is not None
    assert current_palette() is LIGHT
    window.theme_button.click()
    assert current_palette() is DARK
    assert DARK.bg in app.styleSheet()
    assert window.sidebar.heading_color == DARK.muted
    assert load_prefs().dark_theme
    window.theme_button.click()
    assert current_palette() is LIGHT


def test_dark_theme_restored_on_start(qtbot: QtBot, base_layout: Layout) -> None:
    save_prefs(UiPrefs(dark_theme=True))
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    assert main.theme_button.isChecked()
    assert current_palette() is DARK


def test_run_table_recoloured_on_switch(window: UnifiedWindow) -> None:
    page = window.run_page
    page._on_started([{"part_code": "R1", "feeder_id": "f1", "target_x": 1.0, "target_y": 2.0}])
    page._on_step_state(0, "done")
    item = page.table.item(0, 4)
    assert item.foreground().color().name() == step_color("done", "light")
    window.set_dark_theme(True)
    assert item.foreground().color().name() == step_color("done", "dark")
