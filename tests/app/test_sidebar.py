"""Tests of the grouped sidebar: headings, role filtering and glyph icons."""
from __future__ import annotations

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.ui.safety import Role
from pnp_app.ui.sidebar import SIDEBAR_GLYPHS, SIDEBAR_GROUPS, GroupedSidebar, glyph_icon
from pnp_app.ui.unified_window import SIDEBAR_ITEMS, UnifiedWindow
from pnp_simlab.model.layout import Layout


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_items_follow_group_order() -> None:
    titles = [title for title, _ in SIDEBAR_ITEMS]
    assert titles[0] == "Bảng điều khiển"
    assert titles.index("Chạy") < titles.index("Feeder") < titles.index("Máy")
    assert titles[-1] == "Trợ giúp"
    assert len(titles) == len(set(titles))


def test_every_page_has_a_glyph() -> None:
    for _group, items in SIDEBAR_GROUPS:
        for title, _ in items:
            assert title in SIDEBAR_GLYPHS


def test_glyph_icon_is_not_null(qtbot: QtBot) -> None:
    assert not glyph_icon("▶", "#1565c0").isNull()


def test_operator_sees_only_non_empty_groups(window: UnifiedWindow) -> None:
    assert window.access.role is Role.OPERATOR
    headings = window.sidebar.visible_headings()
    assert "Vận hành" in headings
    assert "Chuẩn bị" not in headings  # all its pages need the engineer role
    assert "Kỹ thuật" not in headings


def test_engineer_sees_all_groups(window: UnifiedWindow) -> None:
    assert window.access.unlock("1234")
    assert window.sidebar.visible_headings() == [group for group, _ in SIDEBAR_GROUPS]


def test_heading_only_on_first_item_of_group(qtbot: QtBot) -> None:
    sidebar = GroupedSidebar()
    qtbot.addWidget(sidebar)
    sidebar.add_page("A", "", "G1")
    sidebar.add_page("B", "", "G1")
    sidebar.add_page("C", "", "G2")
    assert [sidebar.heading_for_row(r) for r in range(3)] == ["G1", "", "G2"]
    sidebar.item(0).setHidden(True)
    assert sidebar.heading_for_row(1) == "G1"


def test_heading_rows_are_taller(qtbot: QtBot) -> None:
    sidebar = GroupedSidebar()
    qtbot.addWidget(sidebar)
    sidebar.add_page("A", "", "G1")
    sidebar.add_page("B", "", "G1")
    sidebar.resize(200, 300)
    sidebar.show()
    first = sidebar.visualItemRect(sidebar.item(0)).height()
    second = sidebar.visualItemRect(sidebar.item(1)).height()
    assert first > second
    heading_point = sidebar.visualItemRect(sidebar.item(0)).topLeft()
    heading_point.setY(heading_point.y() + 2)
    assert sidebar.is_heading_point(heading_point)
