"""Tests of the error guide button, the help error section and the error history."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.error_history import ErrorHistory, error_title
from pnp_app.ui.help_page import HelpPage, errors_html
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_history_is_bounded_and_persisted(tmp_path: Path) -> None:
    history = ErrorHistory(tmp_path / "h.yaml", limit=3)
    for index in range(5):
        history.add("E201", f"lần {index}", when=datetime(2026, 1, 1, 8, 0, index))
    assert [r.detail for r in history.records] == ["lần 2", "lần 3", "lần 4"]
    assert history.recent(1)[0].detail == "lần 4"
    again = ErrorHistory(tmp_path / "h.yaml", limit=3)
    again.load()
    assert again.records == history.records
    assert "08:00:04" in again.records[-1].summary()


def test_unknown_code_title() -> None:
    assert error_title("E201") == "Máy chưa home"
    assert error_title("XYZ") == "Lỗi"


def test_help_lists_every_error_code() -> None:
    text = errors_html()
    assert 'name="E201"' in text and 'name="E902"' in text


def test_help_page_shows_history(qtbot: QtBot, tmp_path: Path) -> None:
    history = ErrorHistory(tmp_path / "h.yaml")
    page = HelpPage(history=history)
    qtbot.addWidget(page)
    assert page.history_list.item(0).text() == "Chưa có lỗi nào"
    history.add("E202", "X vượt 400")
    page.refresh_history()
    assert "E202" in page.history_list.item(0).text()
    page.show_error("E202")  # must not raise


def test_error_is_recorded_and_guide_opens_help(window: UnifiedWindow, qtbot: QtBot) -> None:
    window.show()
    qtbot.waitExposed(window)
    window._on_error("E201", "jog khi chưa home")
    assert window.error_history.recent(1)[0].code == "E201"
    assert "E201" in window.help_page.history_list.item(0).text()
    window.error_guide_button.click()
    assert window.pages.currentWidget() is window.help_page
    window._error_box.close()


def test_dashboard_opens_error_history(window: UnifiedWindow) -> None:
    window.access.unlock("1234")
    window.dashboard_page.btn_errors.click()
    assert window.pages.currentWidget() is window.help_page


def test_operator_can_open_help_from_error(window: UnifiedWindow) -> None:
    window.open_help("E301")
    assert window.pages.currentWidget() is window.help_page
