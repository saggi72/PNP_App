"""Regression: the window and the operation screen fit a 1366x768 display."""
from __future__ import annotations

import pytest
from PyQt6.QtWidgets import QToolBar
from pytestqt.qtbot import QtBot

from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout

SCREEN_W, SCREEN_H = 1366, 768
TITLE_BAR = 32  # window frame drawn by the OS


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    yield main
    main.close()


@pytest.mark.parametrize("large", [False, True])
def test_window_fits_small_screen(window: UnifiedWindow, large: bool) -> None:
    window.set_large_font(large)
    hint = window.minimumSizeHint()
    assert hint.width() <= SCREEN_W and hint.height() <= SCREEN_H - TITLE_BAR


def test_operation_page_fits_without_scrolling(window: UnifiedWindow) -> None:
    header = max(
        bar.sizeHint().height() for bar in window.findChildren(QToolBar) if bar.parent() is window
    )
    status = window.statusBar().sizeHint().height()
    available_h = SCREEN_H - TITLE_BAR - header - status - 24
    available_w = SCREEN_W - window.sidebar.maximumWidth() - 24
    hint = window.operation_page.minimumSizeHint()
    assert hint.width() <= available_w, hint
    assert hint.height() <= available_h, (hint, available_h)


def test_header_fits_in_one_row(window: UnifiedWindow) -> None:
    bar = next(b for b in window.findChildren(QToolBar) if b.parent() is window)
    widths = [
        bar.widgetForAction(action).sizeHint().width()
        for action in bar.actions()
        if bar.widgetForAction(action) is not None and bar.widgetForAction(action).isVisibleTo(window)
    ]
    assert sum(widths) <= SCREEN_W, widths


def test_run_page_fits_width(window: UnifiedWindow) -> None:
    available_w = SCREEN_W - window.sidebar.maximumWidth() - 24
    assert window.run_page.minimumSizeHint().width() <= available_w
