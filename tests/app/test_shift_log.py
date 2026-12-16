"""Tests of the shift log: records, CSV storage, export and the window hook."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.prefs import load_prefs
from pnp_app.shift_log import (
    HEADERS_VI,
    append_record,
    export_csv,
    load_records,
    log_path,
    make_record,
)
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout

T0 = datetime(2026, 12, 15, 8, 0, 0)
T1 = datetime(2026, 12, 15, 8, 1, 0)


def test_make_record_computes_cph() -> None:
    record = make_record(T0, T1, " An ", "Vận hành", 10, 10, 1, True)
    assert record.duration_s == 60.0
    assert record.cph == 600.0
    assert record.operator == "An"
    assert record.result == "Hoàn thành"
    stopped = make_record(T0, T0, "", "Kỹ sư", 5, 0, 0, False, "E-STOP")
    assert stopped.cph == 0.0 and stopped.result == "Dừng: E-STOP"
    assert stopped.operator == "(chưa nhập tên)"


def test_append_and_load_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "log.csv"
    first = make_record(T0, T1, "An", "Vận hành", 3, 3, 0, True)
    second = make_record(T0, T1, "Bình", "Kỹ sư", 4, 2, 2, False, "lỗi")
    append_record(first, path)
    append_record(second, path)
    assert load_records(path) == [first, second]
    with path.open("a", encoding="utf-8") as handle:
        handle.write("hỏng,dòng\n")
    assert len(load_records(path)) == 2


def test_export_has_vietnamese_headers(tmp_path: Path) -> None:
    record = make_record(T0, T1, "An", "Vận hành", 3, 3, 0, True)
    out = export_csv([record], tmp_path / "x.csv")
    text = out.read_text(encoding="utf-8-sig").splitlines()
    assert text[0].split(",") == list(HEADERS_VI)
    assert "An" in text[1]


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_operator_name_is_saved(window: UnifiedWindow) -> None:
    window.operator_edit.setText("Chi")
    window.operator_edit.editingFinished.emit()
    assert load_prefs().operator_name == "Chi"


def test_finished_job_is_logged_and_shown(window: UnifiedWindow) -> None:
    window.operator_edit.setText("Dũng")
    steps = [{"part_code": "R1", "feeder_id": "f1", "target_x": 1.0, "target_y": 1.0}]
    window.job_runner.started.emit(steps)
    window.job_runner.step_state.emit(0, "done")
    window.job_runner.finished.emit(True, "Xong 1 linh kiện")
    records = load_records(log_path())
    assert len(records) == 1
    assert records[0].operator == "Dũng"
    assert records[0].role == "Vận hành"
    assert records[0].placed == 1 and records[0].total == 1
    assert window.reports_page.shift_table.rowCount() == 1
    assert window.reports_page.shift_table.item(0, 2).text() == "Dũng"


def test_export_shift_log_from_reports(window: UnifiedWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    from PyQt6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    append_record(make_record(T0, T1, "An", "Vận hành", 1, 1, 0, True))
    path = window.reports_page.export_shift_log()
    assert path.is_file()
    assert "An" in path.read_text(encoding="utf-8-sig")


@pytest.mark.parametrize(
    ("value", "expected"),
    [("=HYPERLINK(1)", "'=HYPERLINK(1)"), ("+1+1", "'+1+1"), ("@SUM", "'@SUM"),
     ("-2.5", "-2.5"), ("Dũng", "Dũng"), ("", "")],
)
def test_csv_cells_cannot_inject_formulas(value: str, expected: str) -> None:
    from pnp_app.shift_log import csv_cell

    assert csv_cell(value) == expected
