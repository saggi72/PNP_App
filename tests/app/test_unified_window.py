"""pytest-qt tests of the unified window: sidebar, machine page and SimLab page."""
from __future__ import annotations

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.ui.unified_window import SIDEBAR_ITEMS, UnifiedWindow
from pnp_simlab.model.layout import Layout
from pnp_simlab.ui.simlab_page import SimLabPage
from pnp_studio.ui.machine_page import MachinePage


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_sidebar_has_all_items(window: UnifiedWindow) -> None:
    assert window.sidebar.count() == len(SIDEBAR_ITEMS) == 15
    titles = [window.sidebar.item(i).text() for i in range(window.sidebar.count())]
    assert "Máy" in titles
    assert "SimLab" in titles


def test_pages_are_machine_and_simlab(window: UnifiedWindow) -> None:
    assert isinstance(window.machine_page, MachinePage)
    assert isinstance(window.simlab_page, SimLabPage)
    assert window.pages.indexOf(window.machine_page) >= 0
    assert window.pages.indexOf(window.simlab_page) >= 0


def test_sidebar_switches_pages(window: UnifiedWindow) -> None:
    titles = [window.sidebar.item(i).text() for i in range(window.sidebar.count())]
    window.sidebar.setCurrentRow(titles.index("SimLab"))
    assert window.pages.currentWidget() is window.simlab_page
    window.sidebar.setCurrentRow(titles.index("Máy"))
    assert window.pages.currentWidget() is window.machine_page


def test_connect_transitions_to_connected(window: UnifiedWindow, qtbot: QtBot) -> None:
    window.controller.connect()
    qtbot.waitUntil(lambda: window.controller.state.value == "CONNECTED", timeout=5000)
    qtbot.waitUntil(lambda: "Đã kết nối" in window.connection_label.text(), timeout=5000)


def test_estop_button_latches(window: UnifiedWindow, qtbot: QtBot) -> None:
    window.controller.connect()
    qtbot.waitUntil(lambda: window.controller.state.value == "CONNECTED", timeout=5000)
    window.estop_button.click()
    qtbot.waitUntil(lambda: window.controller.state.value == "ESTOP", timeout=5000)
    qtbot.waitUntil(lambda: "ESTOP" in window.state_label.text(), timeout=5000)


def test_jog_moves_the_simlab_world(window: UnifiedWindow, qtbot: QtBot) -> None:
    window.controller.connect()
    qtbot.waitUntil(lambda: window.controller.state.value == "CONNECTED", timeout=5000)
    window.controller.home()
    qtbot.waitUntil(lambda: window.controller.state.value == "IDLE", timeout=10000)
    before = window.driver.get_position()["X"]
    window.controller.jog("X", 1.0)
    qtbot.waitUntil(
        lambda: abs(window.driver.get_position()["X"] - (before + 1.0)) < 0.5, timeout=10000
    )


def test_close_stops_controller(window: UnifiedWindow) -> None:
    window.close()
    assert window.controller.state.value in ("DISCONNECTED", "CONNECTED", "IDLE")


def test_header_state_chip_follows_state(window: UnifiedWindow, qtbot: QtBot) -> None:
    assert window.state_chip.text() == "Chưa kết nối"
    window.controller.connect()
    qtbot.waitUntil(lambda: window.state_chip.text() == "Đã kết nối", timeout=5000)
    assert "#1e88e5" in window.state_chip.styleSheet()
    assert window.state_chip.minimumHeight() >= 48


def test_header_position_block_updates(window: UnifiedWindow, qtbot: QtBot) -> None:
    from pnp_app.ui.unified_window import format_position

    assert set(window.header_position_labels) == set(window.position_labels)
    window.controller.connect()
    qtbot.waitUntil(lambda: window.controller.state.value == "CONNECTED", timeout=5000)
    window.controller.home()
    qtbot.waitUntil(lambda: window.controller.state.value == "IDLE", timeout=10000)
    before = window.driver.get_position()["X"]
    window.controller.jog("X", 1.0)
    qtbot.waitUntil(
        lambda: abs(float(window.header_position_labels["X"].text()) - (before + 1.0)) < 0.01,
        timeout=10000,
    )
    assert format_position(-2.5) == "   -2.500"
