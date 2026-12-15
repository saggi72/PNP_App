"""Tests of the operator run page and the pausable, failure-aware job runner."""
from __future__ import annotations

from concurrent.futures import Future
from typing import Any

import pytest
from PyQt6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from pnp_app.ui.job_page import JobRunner
from pnp_app.ui.run_page import RunPage, format_duration
from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.config.schema import MachineConfig


class FakeController:
    """Controller stand-in: every move succeeds unless it is told to fail."""

    def __init__(self) -> None:
        self.fail_moves = 0
        self.moves = 0

    def _done(self, value: Any = None) -> Future[Any]:
        future: Future[Any] = Future()
        future.set_result(value)
        return future

    def move_to(self, targets: dict[str, float], speed_factor: float = 1.0) -> Future[Any]:
        self.moves += 1
        if self.fail_moves > 0:
            self.fail_moves -= 1
            future: Future[Any] = Future()
            future.set_exception(RuntimeError("move failed"))
            return future
        return self._done()

    def set_actuator(self, name: str, on: bool) -> Future[Any]:
        return self._done()


def _steps(count: int) -> list[dict[str, float | str]]:
    return [
        {
            "part_code": f"R{i}",
            "feeder_id": "f1",
            "package": "0603",
            "feeder_x": 10.0,
            "feeder_y": 10.0,
            "target_x": 50.0 + i,
            "target_y": 60.0,
        }
        for i in range(count)
    ]


@pytest.fixture()
def cfg(base_layout: Layout) -> MachineConfig:
    return layout_to_config(base_layout)


@pytest.fixture()
def fake() -> FakeController:
    return FakeController()


@pytest.fixture()
def runner(fake: FakeController, base_layout: Layout, cfg: MachineConfig) -> JobRunner:
    return JobRunner(fake, SimContext(base_layout), cfg)  # type: ignore[arg-type]


@pytest.fixture()
def page(runner: JobRunner, qtbot: QtBot) -> RunPage:
    widget = RunPage(runner, lambda: runner.start(_steps(3)))
    qtbot.addWidget(widget)
    return widget


def test_format_duration() -> None:
    assert format_duration(0) == "00:00"
    assert format_duration(75) == "01:15"
    assert format_duration(3725) == "1:02:05"
    assert format_duration(-5) == "00:00"


def test_job_runs_and_fills_table(page: RunPage, runner: JobRunner, qtbot: QtBot) -> None:
    page.btn_run.click()
    qtbot.waitUntil(lambda: page.chip.text() == "Hoàn thành", timeout=5000)
    assert page.table.rowCount() == 3
    assert [page.table.item(r, 4).text() for r in range(3)] == ["Xong"] * 3
    assert page.tile_placed.value.text() == "3/3"
    assert page.progress.value() == 100
    assert page.cph() > 0
    assert page.btn_run.isEnabled()


def test_failure_waits_then_retry(
    page: RunPage, runner: JobRunner, fake: FakeController, qtbot: QtBot
) -> None:
    fake.fail_moves = 1
    page.btn_run.click()
    qtbot.waitUntil(lambda: page.btn_retry.isVisibleTo(page), timeout=5000)
    assert page.table.item(0, 4).text() == "Lỗi"
    assert page.tile_errors.value.text() == "1"
    page.btn_retry.click()
    qtbot.waitUntil(lambda: page.chip.text() == "Hoàn thành", timeout=5000)
    assert page.table.item(0, 4).text() == "Xong"


def test_failure_skip(page: RunPage, fake: FakeController, qtbot: QtBot) -> None:
    fake.fail_moves = 1
    page.btn_run.click()
    qtbot.waitUntil(lambda: page.btn_skip.isVisibleTo(page), timeout=5000)
    page.btn_skip.click()
    qtbot.waitUntil(lambda: page.chip.text() == "Hoàn thành", timeout=5000)
    assert page.table.item(0, 4).text() == "Bỏ qua"
    assert page.table.item(1, 4).text() == "Xong"


def test_failure_abort(page: RunPage, fake: FakeController, qtbot: QtBot) -> None:
    fake.fail_moves = 1
    page.btn_run.click()
    qtbot.waitUntil(lambda: page.btn_abort.isVisibleTo(page), timeout=5000)
    page.btn_abort.click()
    qtbot.waitUntil(lambda: page.chip.text() == "Đã dừng", timeout=5000)
    assert not page.btn_retry.isVisibleTo(page)


def test_failure_ends_job_without_ui_decision(
    runner: JobRunner, qtbot: QtBot, fake: FakeController
) -> None:
    fake.fail_moves = 1
    results: list[tuple[bool, str]] = []
    runner.finished.connect(lambda ok, msg: results.append((ok, msg)))
    runner.start(_steps(2))
    qtbot.waitUntil(lambda: bool(results), timeout=5000)
    assert results[0][0] is False


def test_pause_and_resume(page: RunPage, runner: JobRunner, qtbot: QtBot) -> None:
    runner.start(_steps(40))
    runner.pause()
    qtbot.waitUntil(lambda: page.chip.text() == "Tạm dừng", timeout=5000)
    assert page.btn_pause.text() == "Tiếp tục"
    assert runner.is_paused()
    qtbot.waitUntil(runner.held_at_gate.is_set, timeout=5000)  # thread parked at the gate
    frozen = page._done
    QApplication.processEvents()  # deliver anything already emitted
    assert page._done == frozen
    assert runner.held_at_gate.is_set()
    runner.resume()
    qtbot.waitUntil(lambda: page.chip.text() == "Hoàn thành", timeout=10000)
    assert not runner.is_paused()


def test_stop_while_paused(page: RunPage, runner: JobRunner, qtbot: QtBot) -> None:
    runner.start(_steps(40))
    runner.pause()
    qtbot.waitUntil(lambda: page.chip.text() == "Tạm dừng", timeout=5000)
    runner.stop()
    qtbot.waitUntil(lambda: page.chip.text() == "Đã dừng", timeout=5000)
    assert not runner.running()


def test_remaining_time_needs_a_placement(page: RunPage) -> None:
    assert page.remaining_s() is None
    assert page.cph() == 0.0


def test_run_page_embeds_live_3d_view(
    base_layout: Layout, cfg: MachineConfig, qtbot: QtBot
) -> None:
    context = SimContext(base_layout)
    _ = context.world
    runner = JobRunner(FakeController(), context, cfg)  # type: ignore[arg-type]
    widget = RunPage(runner, lambda: None, context=context)
    qtbot.addWidget(widget)
    assert widget.view3d is not None
    assert widget.view3d.compact
    assert "f1" in widget.view3d._actors
    widget._update_view3d()  # hidden: must not raise
    widget.show()
    widget._update_view3d()
    widget.stop()


def test_run_page_rebuilds_view_when_layout_changed(
    base_layout: Layout, cfg: MachineConfig, qtbot: QtBot
) -> None:
    context = SimContext(base_layout)
    _ = context.world
    runner = JobRunner(FakeController(), context, cfg)  # type: ignore[arg-type]
    widget = RunPage(runner, lambda: None, context=context)
    qtbot.addWidget(widget)
    assert widget.view3d is not None
    old_key = widget._layout_key
    feeder = next(c for c in context.layout.components if c.id == "f1")
    feeder.x_mm += 25.0
    widget.show()
    assert widget._layout_key != old_key
    assert widget.view3d._positions["f1"][0] == feeder.x_mm
    widget.stop()
