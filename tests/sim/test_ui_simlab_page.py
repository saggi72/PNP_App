"""Tests of the SimLab page: the scenario runner button."""
from __future__ import annotations

from pathlib import Path

from pytestqt.qtbot import QtBot

from pnp_simlab.model.layout import Layout
from pnp_simlab.ui.simlab_page import SimLabPage

SCENARIOS = Path(__file__).resolve().parents[2] / "scenarios"


def test_run_scenario_path_logs_and_passes(base_layout: Layout, qtbot: QtBot) -> None:
    """Nút chạy kịch bản chạy smoke.yaml và ghi kết quả vào Trace."""
    page = SimLabPage(base_layout)
    qtbot.addWidget(page)
    result = page.run_scenario_path(SCENARIOS / "smoke.yaml")
    assert result.passed, result.checks
    assert result.placements == 5
    text = page.trace_view.view.toPlainText()
    assert "Chạy kịch bản smoke" in text
    assert "Kết quả smoke: ĐẠT" in text
