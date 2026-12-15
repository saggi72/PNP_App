"""Tests of the operator safety layer: roles, E-STOP banner, shortcut and confirmations."""
from __future__ import annotations

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.ui.safety import (
    DEFAULT_ENGINEER_PIN,
    OPERATOR_PAGES,
    PIN_ENV_VAR,
    AccessControl,
    EstopBanner,
    Role,
    engineer_pin,
)
from pnp_app.ui.unified_window import SIDEBAR_ITEMS, UnifiedWindow
from pnp_simlab.model.layout import Layout


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def _hidden_titles(window: UnifiedWindow) -> set[str]:
    return {
        window.sidebar.item(i).text()
        for i in range(window.sidebar.count())
        if window.sidebar.item(i).isHidden()
    }


def test_pin_defaults_and_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PIN_ENV_VAR, raising=False)
    assert engineer_pin() == DEFAULT_ENGINEER_PIN
    monkeypatch.setenv(PIN_ENV_VAR, "9999")
    assert engineer_pin() == "9999"


def test_access_control_unlock_and_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(PIN_ENV_VAR, raising=False)
    access = AccessControl()
    assert access.role is Role.OPERATOR
    assert not access.can_open("Máy")
    assert not access.unlock("0000")
    assert access.role is Role.OPERATOR
    assert access.unlock(DEFAULT_ENGINEER_PIN)
    assert access.can_open("Máy")
    access.lock()
    assert not access.can_open("SimLab")


def test_operator_pages_exist_in_sidebar() -> None:
    titles = {title for title, _ in SIDEBAR_ITEMS}
    assert OPERATOR_PAGES <= titles


def test_window_starts_as_operator(window: UnifiedWindow) -> None:
    assert window.access.role is Role.OPERATOR
    assert _hidden_titles(window) == {t for t, _ in SIDEBAR_ITEMS} - OPERATOR_PAGES
    assert window.pages.currentWidget() is window.dashboard_page


def test_unlock_shows_engineer_pages(window: UnifiedWindow) -> None:
    assert window.access.unlock(DEFAULT_ENGINEER_PIN)
    assert _hidden_titles(window) == set()
    window.access.lock()
    assert "Máy" in _hidden_titles(window)


def test_locking_leaves_a_hidden_page(window: UnifiedWindow) -> None:
    window.access.unlock(DEFAULT_ENGINEER_PIN)
    window.sidebar.setCurrentRow([t for t, _ in SIDEBAR_ITEMS].index("SimLab"))
    window.access.lock()
    assert not window.sidebar.currentItem().isHidden()


def test_banner_follows_estop_state(qtbot: QtBot) -> None:
    banner = EstopBanner()
    qtbot.addWidget(banner)
    banner.show()
    banner.set_state("ESTOP")
    assert banner.isVisible()
    banner.set_state("IDLE")
    assert not banner.isVisible()


def test_estop_banner_and_reset(window: UnifiedWindow, qtbot: QtBot) -> None:
    window.show()
    window.controller.connect()
    qtbot.waitUntil(lambda: window.controller.state.value == "CONNECTED", timeout=5000)
    window.estop_button.click()
    qtbot.waitUntil(lambda: window.estop_banner.isVisible(), timeout=5000)
    window.estop_banner.reset_button.click()
    qtbot.waitUntil(lambda: not window.estop_banner.isVisible(), timeout=5000)


def test_escape_shortcut_triggers_estop(window: UnifiedWindow, qtbot: QtBot) -> None:
    window.controller.connect()
    qtbot.waitUntil(lambda: window.controller.state.value == "CONNECTED", timeout=5000)
    assert window.estop_shortcut.key().toString() == "Esc"
    window.estop_shortcut.activated.emit()
    qtbot.waitUntil(lambda: window.controller.state.value == "ESTOP", timeout=5000)


def test_job_run_asks_for_confirmation(window: UnifiedWindow) -> None:
    asked: list[str] = []

    def deny(title: str, _text: str) -> bool:
        asked.append(title)
        return False

    window.job_page.confirm = deny
    window.job_page.add_row()
    window.job_page.start_job()
    assert asked == ["Chạy job"]
    assert not window.job_runner.running()


def test_remove_row_asks_for_confirmation(window: UnifiedWindow) -> None:
    window.job_page.add_row()
    window.job_page.table.setCurrentCell(0, 0)
    window.job_page.confirm = lambda _t, _x: False
    window.job_page.remove_row()
    assert window.job_page.table.rowCount() == 1
    window.job_page.confirm = lambda _t, _x: True
    window.job_page.remove_row()
    assert window.job_page.table.rowCount() == 0


def test_home_can_be_vetoed(window: UnifiedWindow, qtbot: QtBot) -> None:
    window.controller.connect()
    qtbot.waitUntil(lambda: window.controller.state.value == "CONNECTED", timeout=5000)
    calls: list[bool] = []
    window.controller.home = lambda: calls.append(True)  # type: ignore[method-assign]
    window.machine_page.confirm_home = lambda: False
    window.machine_page._on_home()
    assert calls == []  # vetoed before reaching the controller (decided synchronously)
    assert window.controller.state.value == "CONNECTED"
