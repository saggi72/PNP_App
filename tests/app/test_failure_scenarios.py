"""Regression tests for real-world failures during a job (no real port, no sleeps)."""
from __future__ import annotations

import threading
from concurrent.futures import Future
from typing import Any

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.run_options import RunOptions
from pnp_app.ui.job_page import JobRunner
from pnp_app.ui.run_page import RunPage
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.core.errors import ErrorCode, PnpError


class State:
    def __init__(self) -> None:
        self.value = "IDLE"


class Machine:
    """Controller stand-in: records calls, can fail on the Nth move with a machine state."""

    def __init__(self) -> None:
        self.state = State()
        self.moves: list[dict[str, float]] = []
        self.outputs: list[tuple[str, bool]] = []
        self.pressures: list[float] = []
        self.fail_on_move: int | None = None
        self.fail_state = "ESTOP"
        self.block = threading.Event()
        self.block.set()

    def _done(self, value: Any = None, error: Exception | None = None) -> Future[Any]:
        future: Future[Any] = Future()
        if error is not None:
            future.set_exception(error)
        else:
            future.set_result(value)
        return future

    def move_to(self, targets: dict[str, float], speed_factor: float = 1.0) -> Future[Any]:
        self.block.wait(5)
        if self.state.value in ("ESTOP", "DISCONNECTED"):
            return self._done(error=PnpError(ErrorCode.INVALID_STATE, self.state.value))
        if self.fail_on_move is not None and len(self.moves) == self.fail_on_move:
            self.fail_on_move = None
            self.state.value = self.fail_state
            return self._done(error=PnpError(ErrorCode.ESTOP_ACTIVE, "E-STOP"))
        self.moves.append(dict(targets))
        return self._done()

    def set_actuator(self, name: str, on: bool) -> Future[Any]:
        self.outputs.append((name, on))
        return self._done()

    def read_sensor(self, name: str) -> Future[Any]:
        return self._done(self.pressures.pop(0) if self.pressures else -60.0)


def steps(count: int, feeder: str = "f1") -> list[dict[str, float | str]]:
    return [
        {"part_code": f"R{i}", "feeder_id": feeder, "package": "0603", "feeder_x": 10.0,
         "feeder_y": 10.0, "target_x": 50.0 + i, "target_y": 60.0, "rotation": 0.0}
        for i in range(count)
    ]


@pytest.fixture()
def machine() -> Machine:
    return Machine()


@pytest.fixture()
def runner(machine: Machine, base_layout: Layout) -> JobRunner:
    job = JobRunner(machine, SimContext(base_layout), layout_to_config(base_layout))  # type: ignore[arg-type]
    job.feeder_remaining = lambda _fid: None
    return job


def run(runner: JobRunner, qtbot: QtBot, rows: list[dict[str, float | str]]) -> tuple[bool, str]:
    with qtbot.waitSignal(runner.finished, timeout=10000) as blocker:
        runner.start(rows)
    ok, message = blocker.args  # type: ignore[misc]
    runner.join(2.0)
    return bool(ok), str(message)


def vacuum(runner: JobRunner) -> str:
    return runner.cfg.nozzles[0].vacuum_actuator


@pytest.mark.parametrize(("fail_state", "word"), [("DISCONNECTED", "mất kết nối"),
                                                  ("ESTOP", "dừng khẩn cấp")])
def test_machine_lost_mid_job_stops_with_vacuum_off(
    runner: JobRunner, machine: Machine, qtbot: QtBot, fail_state: str, word: str
) -> None:
    machine.fail_state = fail_state
    machine.fail_on_move = 3  # row 0 pick+place, row 1 pick, then the row-1 place fails
    ok, message = run(runner, qtbot, steps(4))
    assert not ok
    assert word in message and "2/4" in message
    assert machine.outputs[-1] == (vacuum(runner), False)


@pytest.mark.parametrize("fail_on_move", [2, 3], ids=["during-pick", "during-place"])
def test_estop_then_reset_and_rerun_from_row(
    runner: JobRunner, machine: Machine, qtbot: QtBot, fail_on_move: int
) -> None:
    machine.fail_on_move = fail_on_move
    ok, _message = run(runner, qtbot, steps(3))
    assert not ok
    assert machine.outputs[-1] == (vacuum(runner), False)
    machine.state.value = "IDLE"  # Reset + Home by the operator
    machine.moves.clear()
    runner.options = RunOptions(start_row=1)
    ok, _message = run(runner, qtbot, steps(3))
    assert ok
    places = [m for m in machine.moves if m.get("X") != 10.0]
    assert places == [{"X": 51.0, "Y": 60.0}, {"X": 52.0, "Y": 60.0}]  # exact targets, no offset


def test_feeder_out_of_tape_names_the_feeder_and_asks(
    runner: JobRunner, machine: Machine, qtbot: QtBot
) -> None:
    left = {"f7": 0}
    runner.feeder_remaining = lambda fid: left.get(fid)
    runner.ask_on_error = True
    errors: list[str] = []
    runner.step_error.connect(lambda _row, text: errors.append(text))
    with qtbot.waitSignal(runner.step_error, timeout=5000):
        runner.start(steps(3, "f7"))
    assert "Feeder f7 hết băng" in errors[0]
    assert runner.running()  # waiting for the operator, nothing picked
    assert machine.moves == []
    left["f7"] = 50  # operator reloads the tape
    with qtbot.waitSignal(runner.finished, timeout=5000) as blocker:
        runner.resolve_failure("retry")
    assert blocker.args[0] is True


def test_feeder_out_of_tape_without_asking_stops(runner: JobRunner, qtbot: QtBot) -> None:
    runner.feeder_remaining = lambda _fid: 0
    ok, message = run(runner, qtbot, steps(2, "f3"))
    assert not ok and "f3" in message


def test_simlab_feeder_counts_are_used(base_layout: Layout, machine: Machine) -> None:
    context = SimContext(base_layout)
    job = JobRunner(machine, context, layout_to_config(base_layout))  # type: ignore[arg-type]
    assert job.feeder_remaining("x") is None  # world not built: unknown
    feeder_id, feeder = next(iter(context.world.feeders.items()))
    assert job.feeder_remaining(feeder_id) == feeder.count


def test_repeated_pick_failures_retry_reject_and_count(
    runner: JobRunner, machine: Machine, qtbot: QtBot
) -> None:
    page = RunPage(runner, lambda: None)
    qtbot.addWidget(page)
    runner.ask_on_error = True
    runner.options = RunOptions(vacuum_check=True, pick_retries=2, reject_position={"X": 5.0, "Y": 5.0})
    machine.pressures = [-5.0] * 3  # three weak readings: all attempts fail
    with qtbot.waitSignal(runner.step_error, timeout=5000):
        runner.start(steps(2))
    assert machine.moves.count({"X": 5.0, "Y": 5.0}) == 3  # each failed attempt goes to the reject bin
    assert machine.moves.count({"X": 10.0, "Y": 10.0}) == 3
    qtbot.waitUntil(lambda: page.job_summary()[2] == 1, timeout=2000)
    with qtbot.waitSignal(runner.finished, timeout=5000) as blocker:
        runner.resolve_failure("skip")
    assert blocker.args[0] is True
    assert page.job_summary()[2] == 1


def test_stop_while_paused(runner: JobRunner, machine: Machine, qtbot: QtBot) -> None:
    runner.options = RunOptions(step_mode=True)
    with qtbot.waitSignal(runner.paused_changed, timeout=5000):
        runner.start(steps(3))
    qtbot.waitUntil(runner.held_at_gate.is_set, timeout=5000)
    with qtbot.waitSignal(runner.finished, timeout=5000) as blocker:
        runner.stop()
    assert blocker.args == [False, "Đã dừng"]
    assert runner.join(2.0)
    assert len(machine.moves) == 2  # nothing moved after the pause


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_profile_switch_refused_while_job_runs(window: UnifiedWindow, machine: Machine) -> None:
    window.access.unlock("1234")
    machine.block.clear()  # the job thread waits inside its first move
    window.job_runner.controller = machine  # type: ignore[assignment]
    window.job_runner.feeder_remaining = lambda _fid: None
    window.job_runner.start(steps(2))
    try:
        assert not window.request_profile("anything")
        assert "Không đổi hồ sơ" in window.message_label.text()
    finally:
        window.job_runner.stop()
        machine.block.set()
        assert window.job_runner.join(5.0)


def test_close_window_while_job_runs_does_not_hang(window: UnifiedWindow, qtbot: QtBot) -> None:
    runner = window.job_runner
    runner.feeder_remaining = lambda _fid: None
    window.controller.connect()
    qtbot.waitUntil(lambda: window.controller.state.value == "CONNECTED", timeout=5000)
    window.controller.home()
    qtbot.waitUntil(lambda: window.controller.state.value == "IDLE", timeout=10000)
    started = threading.Event()
    runner.progress.connect(lambda *_: started.set())
    runner.start(steps(50))
    qtbot.waitUntil(started.is_set, timeout=10000)
    window.close()
    assert not runner.running()  # close waited (bounded) for the job thread
    names = {t.name for t in threading.enumerate()}
    assert "pnp-worker" not in names
    assert not window.driver.is_connected()
