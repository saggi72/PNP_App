"""Job page: KiCad import, panelization and fiducial alignment feeding the runner."""
from __future__ import annotations

from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.alignment import BoardTransform
from pnp_app.ui.job_page import JobPage, JobRunner
from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext

POS = """# Ref Val Package PosX PosY Rot Side
C1 100n C_0603_1608Metric 10.0 20.0 90.0 top
R1 10k R_0402_1005Metric 30.0 5.0 0.0 top
U9 MCU QFN-48 1.0 1.0 0.0 bottom
"""


@pytest.fixture()
def page(qtbot: QtBot, base_layout: Layout) -> JobPage:
    context = SimContext(base_layout)
    runner = JobRunner(None, context, layout_to_config(base_layout))  # type: ignore[arg-type]
    widget = JobPage(runner, context)
    qtbot.addWidget(widget)
    return widget


def test_import_kicad_pos(page: JobPage, tmp_path: Path) -> None:
    path = tmp_path / "board.pos"
    path.write_text(POS, encoding="utf-8")
    assert page.load_pos(path) == 2
    steps = page.steps()
    assert steps[0]["package"] == "0603"
    assert steps[0]["feeder_id"] == "f1"  # base layout feeder holds 0603
    assert steps[0]["rotation"] == 90.0
    assert steps[1]["package"] == "0402"


def test_panel_multiplies_steps(page: JobPage) -> None:
    page.add_row(feeder_id="f1", target_x=10.0, target_y=10.0)
    page.spin_cols.setValue(2)
    page.spin_rows.setValue(2)
    page.spin_pitch_x.setValue(50.0)
    page.spin_pitch_y.setValue(60.0)
    page.skip_edit.setText("2,2")
    page.skip_edit.editingFinished.emit()
    steps = page.run_steps()
    assert len(steps) == 3
    assert {(s["target_x"], s["target_y"]) for s in steps} == {(10.0, 10.0), (60.0, 10.0), (10.0, 70.0)}
    assert "3 bản mạch" in page.board_status.text()


def test_alignment_from_fiducial_table(page: JobPage) -> None:
    page.add_row(feeder_id="f1", target_x=10.0, target_y=0.0)
    truth = BoardTransform(5.0, 3.0, 2.0)
    for row, point in enumerate([(0.0, 0.0), (100.0, 0.0), (100.0, 80.0)]):
        page.set_fiducial(row, point, truth.apply(*point))
    result = page.compute_alignment()
    assert result is not None and result.max_mm < 0.01
    assert "xoay +2.000°" in page.board_status.text()
    x, y = truth.apply(10.0, 0.0)
    step = page.run_steps()[0]
    assert step["target_x"] == pytest.approx(x, abs=1e-3)
    assert step["target_y"] == pytest.approx(y, abs=1e-3)
    page.clear_alignment()
    assert page.run_steps()[0]["target_x"] == 10.0


def test_alignment_error_is_reported(page: JobPage) -> None:
    assert page.compute_alignment() is None
    assert "Không căn chỉnh được" in page.board_status.text()


def test_measure_fiducial_uses_head_position(page: JobPage) -> None:
    page.head_position = lambda: {"X": 12.5, "Y": 7.25}
    page.fid_table.setCurrentCell(1, 0)
    page.measure_selected_fiducial()
    assert page.fid_table.item(1, 2).text() == "12.500"
    assert page.fid_table.item(1, 3).text() == "7.250"
