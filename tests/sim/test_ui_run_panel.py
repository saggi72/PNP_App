"""pytest-qt tests for the run panel and the trace view."""
from __future__ import annotations

import csv
import socket
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_simlab.ui.run_panel import STEP_S, RunPanel
from pnp_simlab.ui.trace_view import TraceView


def read_lines(client: socket.socket, count: int) -> list[str]:
    buffer = b""
    while buffer.count(b"\n") < count:
        chunk = client.recv(1024)
        if not chunk:
            break
        buffer += chunk
    return buffer.decode("utf-8").splitlines()


@pytest.fixture()
def panel(qtbot: QtBot, base_layout: Layout) -> RunPanel:
    context = SimContext(base_layout)
    widget = RunPanel(context, lambda: base_layout)
    qtbot.addWidget(widget)
    widget.motion_port.setValue(0)
    widget.feeder_port.setValue(0)
    widget.http_port.setValue(0)
    return widget


def test_start_and_stop_servers(panel: RunPanel) -> None:
    panel.btn_server.setChecked(True)
    assert panel.line is not None
    assert panel.feeder is not None
    assert panel.http is not None
    assert "motion" in panel.ports_text()
    with socket.create_connection(("127.0.0.1", panel.line.port), timeout=5) as client:
        client.sendall(b"M115\n")
        lines = read_lines(client, 2)
    assert lines[0].startswith("FIRMWARE_NAME:PnP-SimLab")
    assert lines[1] == "ok"
    with socket.create_connection(("127.0.0.1", panel.feeder.port), timeout=5) as client:
        client.sendall(b"SCAN\n")
        assert read_lines(client, 2) == ["SLOTS 0", "ok"]
    panel.btn_server.setChecked(False)
    assert panel.line is None
    assert panel.ports_text() == "Server: tắt"


def test_pause_and_step(panel: RunPanel) -> None:
    world = panel.context.world
    panel._on_pause()
    frozen = world.clock.sim_time
    panel._on_tick()
    assert world.clock.sim_time == pytest.approx(frozen)
    panel._on_step()
    assert world.clock.sim_time == pytest.approx(frozen + STEP_S)
    panel._on_run()
    assert not world.clock.paused


def test_speed_slider_sets_clock_speed(panel: RunPanel) -> None:
    world = panel.context.world
    panel.speed_slider.setValue(250)
    assert world.clock.speed == pytest.approx(25.0)
    assert panel.speed_label.text() == "25×"


def test_reset_restores_world(panel: RunPanel) -> None:
    world = panel.context.world
    world.axes["X"] = 100.0
    world.estop = True
    panel._on_reset()
    assert world.axes["X"] == pytest.approx(0.0)
    assert not world.estop


def test_trace_view_records_and_filters(qtbot: QtBot) -> None:
    view = TraceView()
    qtbot.addWidget(view)
    view.line_received.emit(1.0, "motion>", "M115")
    view.line_received.emit(2.0, "feeder>", "SCAN")
    assert view.line_count() == 2
    assert "M115" in view.visible_text()
    view.filter.setText("SCAN")
    assert "M115" not in view.visible_text()
    assert "SCAN" in view.visible_text()


def test_trace_view_pause_keeps_lines(qtbot: QtBot) -> None:
    view = TraceView()
    qtbot.addWidget(view)
    view.pause_box.setChecked(True)
    view.line_received.emit(1.0, "motion>", "G28")
    assert view.line_count() == 1
    assert "G28" not in view.visible_text()
    view.pause_box.setChecked(False)
    assert "G28" in view.visible_text()


def test_trace_view_export_csv(qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    view = TraceView()
    qtbot.addWidget(view)
    view.line_received.emit(1.5, "motion>", "M114")
    target = tmp_path / "trace.csv"
    monkeypatch.setattr(
        "pnp_simlab.ui.trace_view.QFileDialog.getSaveFileName",
        lambda *args, **kwargs: (str(target), "CSV (*.csv)"),
    )
    view._export()
    with target.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    assert rows[0] == ["sim_time", "source", "text"]
    assert rows[1] == ["1.500000", "motion>", "M114"]


def test_trace_shows_app_commands(panel: RunPanel, qtbot: QtBot) -> None:
    view = TraceView()
    qtbot.addWidget(view)
    panel.trace = view.line_received.emit
    panel.btn_server.setChecked(True)
    assert panel.line is not None
    with socket.create_connection(("127.0.0.1", panel.line.port), timeout=5) as client:
        client.sendall(b"M115\n")
        read_lines(client, 2)
    qtbot.waitUntil(lambda: "M115" in view.visible_text(), timeout=5000)
    panel.btn_server.setChecked(False)
