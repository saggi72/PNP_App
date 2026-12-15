"""Advanced job runs: dry run, step mode, restart row, vacuum check and rotation."""
from __future__ import annotations

from concurrent.futures import Future
from typing import Any

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.run_options import RunOptions
from pnp_app.ui.job_page import JobRunner
from pnp_app.ui.run_page import RunPage
from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext


class Recorder:
    """Controller stand-in recording moves, outputs and returning scripted pressures."""

    def __init__(self) -> None:
        self.moves: list[tuple[dict[str, float], float]] = []
        self.outputs: list[tuple[str, bool]] = []
        self.pressures: list[float] = []

    def _done(self, value: Any = None) -> Future[Any]:
        future: Future[Any] = Future()
        future.set_result(value)
        return future

    def move_to(self, targets: dict[str, float], speed_factor: float = 1.0) -> Future[Any]:
        self.moves.append((dict(targets), speed_factor))
        return self._done()

    def set_actuator(self, name: str, on: bool) -> Future[Any]:
        self.outputs.append((name, on))
        return self._done()

    def read_sensor(self, name: str) -> Future[Any]:
        return self._done(self.pressures.pop(0) if self.pressures else -60.0)


def _steps(count: int) -> list[dict[str, float | str]]:
    return [
        {"part_code": f"R{i}", "feeder_id": "f1", "package": "0603", "feeder_x": 10.0,
         "feeder_y": 10.0, "target_x": 50.0 + i, "target_y": 60.0, "rotation": 90.0 if i else 0.0}
        for i in range(count)
    ]


@pytest.fixture()
def rec() -> Recorder:
    return Recorder()


@pytest.fixture()
def runner(rec: Recorder, base_layout: Layout) -> JobRunner:
    return JobRunner(rec, SimContext(base_layout), layout_to_config(base_layout))  # type: ignore[arg-type]


def _run(runner: JobRunner, qtbot: QtBot, steps: list[dict[str, float | str]]) -> list[bool]:
    results: list[bool] = []
    runner.finished.connect(lambda ok, _m: results.append(ok))
    runner.start(steps)
    qtbot.waitUntil(lambda: bool(results), timeout=5000)
    return results


def test_options_helpers() -> None:
    options = RunOptions(package_speed={"QFP": 0.3, "BAD": 9.0})
    assert options.speed_for("QFP") == 0.3
    assert options.speed_for("BAD") == 1.0
    assert options.speed_for("0603") == 1.0
    assert options.vacuum_ok(-45.0) and not options.vacuum_ok(-5.0)


def test_dry_run_never_switches_vacuum(runner: JobRunner, rec: Recorder, qtbot: QtBot) -> None:
    runner.options = RunOptions(dry_run=True)
    assert _run(runner, qtbot, _steps(2)) == [True]
    assert rec.outputs == []
    assert len(rec.moves) >= 4


def test_rotation_and_package_speed(runner: JobRunner, rec: Recorder, qtbot: QtBot) -> None:
    runner.options = RunOptions(package_speed={"0603": 0.5})
    _run(runner, qtbot, _steps(2))
    rotation_axis = runner.cfg.nozzles[0].rotation_axis
    assert ({rotation_axis: 90.0}, 0.5) in rec.moves
    assert all(speed == 0.5 for _t, speed in rec.moves)


def test_start_row_skips_earlier_rows(runner: JobRunner, rec: Recorder, qtbot: QtBot) -> None:
    states: list[tuple[int, str]] = []
    runner.step_state.connect(lambda row, state: states.append((row, state)))
    runner.options = RunOptions(start_row=2)
    _run(runner, qtbot, _steps(3))
    assert (0, "skipped") in states and (1, "skipped") in states
    assert (2, "done") in states
    assert not any(row < 2 and state == "running" for row, state in states)


def test_vacuum_retry_then_success(runner: JobRunner, rec: Recorder, qtbot: QtBot) -> None:
    rec.pressures = [-5.0, -50.0]
    runner.options = RunOptions(vacuum_check=True, reject_position={"X": 300.0, "Y": 5.0})
    assert _run(runner, qtbot, _steps(1)) == [True]
    assert ({"X": 300.0, "Y": 5.0}, 1.0) in rec.moves


def test_vacuum_gives_up_after_retries(runner: JobRunner, rec: Recorder, qtbot: QtBot) -> None:
    rec.pressures = [-1.0, -1.0, -1.0]
    errors: list[str] = []
    runner.step_error.connect(lambda _row, message: errors.append(message))
    runner.options = RunOptions(vacuum_check=True, pick_retries=2)
    assert _run(runner, qtbot, _steps(1)) == [False]
    assert "3 lần" in errors[0]


def test_step_mode_pauses_after_each_part(runner: JobRunner, rec: Recorder, qtbot: QtBot) -> None:
    runner.options = RunOptions(step_mode=True)
    done: list[bool] = []
    runner.finished.connect(lambda ok, _m: done.append(ok))
    runner.start(_steps(2))
    qtbot.waitUntil(runner.is_paused, timeout=5000)
    assert not done
    runner.resume()
    qtbot.waitUntil(lambda: bool(done), timeout=5000)
    assert done == [True]


def test_run_page_passes_options(runner: JobRunner, qtbot: QtBot) -> None:
    page = RunPage(runner, lambda: runner.start(_steps(1)))
    qtbot.addWidget(page)
    page.check_dry.setChecked(True)
    page.spin_start.setValue(1)
    page.btn_run.click()
    qtbot.waitUntil(lambda: page.chip.text() == "Hoàn thành", timeout=5000)
    assert runner.options.dry_run
