"""Load tests: 1000-placement jobs stay responsive and memory stays bounded.

Thresholds are generous (several times the measured values) so slow CI machines pass.
"""
from __future__ import annotations

import time
import tracemalloc
from collections.abc import Iterator

import pytest
from PyQt6.QtCore import QElapsedTimer, QTimer
from PyQt6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from pnp_app.run_options import RunOptions
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout
from tests.app.test_failure_scenarios import Machine

ROWS = 1000


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> Iterator[UnifiedWindow]:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    yield main
    main.job_runner.stop()
    main.job_runner.join(5.0)


def fill(window: UnifiedWindow, rows: int = ROWS) -> float:
    start = time.perf_counter()
    for i in range(rows):
        window.job_page.add_row(f"R{i}", "f1", "0603", 10.0 + i % 100, 10.0 + i // 100, 0.0)
    window.operation_page.reload_table()
    window.run_page.table.setRowCount(0)
    return time.perf_counter() - start


def test_large_job_builds_quickly(window: UnifiedWindow) -> None:
    elapsed = fill(window)
    assert window.operation_page.table.rowCount() == ROWS
    print(f"build {elapsed:.2f} s")
    assert elapsed < 20.0
    start = time.perf_counter()
    steps = window.job_page.steps()
    window.operation_page.canvas.grab()
    assert len(steps) == ROWS
    assert time.perf_counter() - start < 5.0


def run_job(window: UnifiedWindow, qtbot: QtBot, machine: Machine) -> int:
    """Run the whole job on a fast fake machine; returns the worst UI stall in ms."""
    runner = window.job_runner
    runner.controller = machine  # type: ignore[assignment]
    runner.feeder_remaining = lambda _fid: None
    runner.options = RunOptions(dry_run=True)
    worst = 0
    clock = QElapsedTimer()
    clock.start()

    def tick() -> None:
        nonlocal worst
        worst = max(worst, clock.restart())

    timer = QTimer()
    timer.setInterval(10)
    timer.timeout.connect(tick)
    timer.start()
    with qtbot.waitSignal(runner.finished, timeout=120000) as blocker:
        runner.start(window.job_page.steps())
    timer.stop()
    assert blocker.args[0] is True
    runner.join(5.0)
    return worst


def test_ui_stays_responsive_and_memory_bounded(window: UnifiedWindow, qtbot: QtBot) -> None:
    fill(window)
    machine = Machine()
    worst = run_job(window, qtbot, machine)
    print(f"worst stall {worst} ms")
    assert worst < 1500  # ms between timer ticks while 1000 rows stream progress
    QApplication.processEvents()
    tracemalloc.start()
    try:
        baseline = tracemalloc.get_traced_memory()[0]
        for _ in range(3):
            machine.moves.clear()
            run_job(window, qtbot, machine)
            QApplication.processEvents()
        grown = tracemalloc.get_traced_memory()[0] - baseline
    finally:
        tracemalloc.stop()
    print(f"grown {grown / 1e6:.1f} MB")
    assert grown < 30 * 1024 * 1024  # bytes; a leak per row and job would be far larger
    assert window.operation_page.log_view.document().blockCount() <= 1000
    assert window.dashboard_page.events.count() <= 100


def test_shift_table_shows_newest_records_only(window: UnifiedWindow) -> None:
    from datetime import datetime

    from pnp_app.shift_log import append_record, make_record
    from pnp_app.ui.reports_page import MAX_SHIFT_ROWS

    now = datetime(2026, 1, 1, 8, 0, 0)
    for i in range(MAX_SHIFT_ROWS + 20):
        append_record(make_record(now, now, f"op{i}", "Vận hành", 1, 1, 0, True))
    records = window.reports_page.refresh_shift_log()
    assert len(records) == MAX_SHIFT_ROWS + 20  # the file and the export keep everything
    assert window.reports_page.shift_table.rowCount() == MAX_SHIFT_ROWS
    assert window.reports_page.shift_table.item(0, 2).text() == f"op{MAX_SHIFT_ROWS + 19}"
