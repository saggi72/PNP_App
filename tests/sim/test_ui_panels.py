"""pytest-qt tests for the fault panel, camera view, plots and results view."""
from __future__ import annotations

import socket

import pytest
from pytestqt.qtbot import QtBot

from pnp_simlab.engine.faults import FaultKind, TriggerMode
from pnp_simlab.engine.pickplace import PickPlaceEngine
from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_simlab.ui.camera_view import CameraView
from pnp_simlab.ui.fault_panel import FaultPanel
from pnp_simlab.ui.plots import PlotsView
from pnp_simlab.ui.results_view import ResultsView
from pnp_simlab.ui.run_panel import RunPanel
from pnp_studio.core.errors import PnpError
from pnp_studio.core.events import EventBus
from pnp_studio.core.state_machine import MachineState
from pnp_studio.hal.gcode_driver import GcodeMotionDriver
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.transport.serial_transport import SerialTransport


def read_lines(client: socket.socket, count: int) -> list[str]:
    buffer = b""
    while buffer.count(b"\n") < count:
        chunk = client.recv(1024)
        if not chunk:
            break
        buffer += chunk
    return buffer.decode("utf-8").splitlines()


def test_fault_panel_triggers_and_clears(qtbot: QtBot, base_layout: Layout) -> None:
    context = SimContext(base_layout)
    panel = FaultPanel(context)
    qtbot.addWidget(panel)
    panel.set_active(FaultKind.FEEDER_JAM, True)
    assert context.faults.is_active(FaultKind.FEEDER_JAM)
    assert context.world.feeders["f1"].jammed
    panel.set_active(FaultKind.FEEDER_JAM, False)
    assert not context.faults.is_active(FaultKind.FEEDER_JAM)
    assert not context.world.feeders["f1"].jammed


def test_fault_panel_sensor_stuck_uses_target_and_value(
    qtbot: QtBot, base_layout: Layout
) -> None:
    context = SimContext(base_layout)
    panel = FaultPanel(context)
    qtbot.addWidget(panel)
    row = panel._rows[FaultKind.SENSOR_STUCK]
    panel.table.item(row, 2).setText("n1_pressure")
    panel.table.item(row, 3).setText("-12.5")
    panel.set_active(FaultKind.SENSOR_STUCK, True)
    assert context.world.read_sensor("n1_pressure") == pytest.approx(-12.5)


def test_fault_panel_schedule_at_time(qtbot: QtBot, base_layout: Layout) -> None:
    context = SimContext(base_layout)
    panel = FaultPanel(context)
    qtbot.addWidget(panel)
    row = panel._rows[FaultKind.FEEDER_JAM]
    panel.table.setCurrentCell(row, 0)
    panel.mode_combo.setCurrentIndex(
        panel.mode_combo.findData(TriggerMode.AT_TIME)
    )
    panel.param_spin.setValue(2.0)
    panel.schedule_button.click()
    specs = context.faults.specs
    assert len(specs) == 1
    assert specs[0].kind is FaultKind.FEEDER_JAM
    assert specs[0].mode is TriggerMode.AT_TIME
    assert specs[0].at_time_s == pytest.approx(2.0)


def test_fault_panel_refresh_syncs_checkboxes(qtbot: QtBot, base_layout: Layout) -> None:
    context = SimContext(base_layout)
    panel = FaultPanel(context)
    qtbot.addWidget(panel)
    context.faults.trigger(FaultKind.ESTOP)
    panel.refresh()
    row = panel._rows[FaultKind.ESTOP]
    from PyQt6.QtCore import Qt

    assert panel.table.item(row, 1).checkState() == Qt.CheckState.Checked


def test_fault_panel_app_receives_error_code(qtbot: QtBot, base_layout: Layout) -> None:
    context = SimContext(base_layout)
    panel = FaultPanel(context)
    qtbot.addWidget(panel)
    run = RunPanel(context, lambda: base_layout)
    qtbot.addWidget(run)
    run.motion_port.setValue(0)
    run.feeder_port.setValue(0)
    run.http_port.setValue(0)
    run.btn_server.setChecked(True)
    assert run.line is not None
    cfg = layout_to_config(base_layout)
    cfg.motion.port = f"socket://127.0.0.1:{run.line.port}"
    driver = GcodeMotionDriver(SerialTransport(cfg.motion.port, cfg.motion.baud), cfg)
    controller = MachineController(driver, cfg, EventBus())
    controller.start()
    try:
        controller.connect().result(timeout=15)
        controller.home().result(timeout=15)
        panel.set_active(FaultKind.DISCONNECT, True)
        with pytest.raises(PnpError) as excinfo:
            controller.jog("X", 1.0).result(timeout=15)
        assert excinfo.value.code.value == "E102"
        assert controller.state is MachineState.ERROR
    finally:
        controller.stop()
        run.btn_server.setChecked(False)


def test_camera_view_shows_frames(qtbot: QtBot, base_layout: Layout) -> None:
    context = SimContext(base_layout)
    view = CameraView(context)
    qtbot.addWidget(view)
    _ = context.world
    view.refresh()
    assert view.top_label.pixmap() is not None
    assert not view.top_label.pixmap().isNull()
    assert view.bottom_label.pixmap() is not None
    assert not view.bottom_label.pixmap().isNull()


def test_camera_view_lost_signal(qtbot: QtBot, base_layout: Layout) -> None:
    context = SimContext(base_layout)
    view = CameraView(context)
    qtbot.addWidget(view)
    context.world.camera_faults["top"] = "camera_lost"
    view.refresh()
    assert "mất tín hiệu" in view.top_label.text()


def test_plots_sample_curves(qtbot: QtBot, base_layout: Layout) -> None:
    context = SimContext(base_layout)
    view = PlotsView(context)
    qtbot.addWidget(view)
    world = context.world
    world.axes["X"] = 42.0
    world.set_actuator("n1_vac", True)
    world.update_pressures(10.0)
    view.sample()
    _, x_values = view.position_curves["X"].getData()
    assert x_values is not None
    assert list(x_values)[-1] == pytest.approx(42.0)
    _, pressure_values = view.pressure_curves["n1_pressure"].getData()
    assert pressure_values is not None
    assert list(pressure_values)[-1] < 0.0


def test_results_view_summary(qtbot: QtBot, base_layout: Layout) -> None:
    context = SimContext(base_layout)
    view = ResultsView(context)
    qtbot.addWidget(view)
    world = context.world
    engine = PickPlaceEngine(world)
    world.set_actuator("n1_vac", True)
    feeder = world.feeders["f1"]
    nozzle = world.nozzles["n1"]
    world.axes["X"] = feeder.pickup_x_mm - nozzle.offset_x_mm
    world.axes["Y"] = feeder.pickup_y_mm - nozzle.offset_y_mm
    world.axes["Z1"] = world.cfg.axis("Z1").soft_min_mm
    assert engine.pick("n1", "f1").ok
    world.axes["X"] = 150.0
    world.axes["Y"] = 150.0
    engine.place("n1", 150.0, 150.0, ref="R1")
    world.clock.advance_by(10.0)
    view.refresh()
    text = view.summary.text()
    assert "Đặt: 1" in text
    assert "CPH: 360" in text
    assert "Nhặt hỏng: 0" in text


def test_results_view_counts_failed_picks(qtbot: QtBot, base_layout: Layout) -> None:
    context = SimContext(base_layout)
    view = ResultsView(context)
    qtbot.addWidget(view)
    world = context.world
    engine = PickPlaceEngine(world)
    world.feeders["f1"].jammed = True
    engine.pick("n1", "f1")
    view.refresh()
    assert "Nhặt hỏng: 1" in view.summary.text()


def test_results_view_histogram_data(qtbot: QtBot, base_layout: Layout) -> None:
    context = SimContext(base_layout)
    view = ResultsView(context)
    qtbot.addWidget(view)
    world = context.world
    world.placements.append(
        __import__("pnp_simlab.engine.world", fromlist=["PlacementResult"]).PlacementResult(
            ref="R1",
            part_code="R0603",
            target_x_mm=10.0,
            target_y_mm=10.0,
            actual_x_mm=10.01,
            actual_y_mm=10.0,
            error_mm=0.01,
            standing=False,
            sim_time=1.0,
        )
    )
    view.refresh()
    _edges, counts = view.histogram_curve.getData()
    assert counts is not None
    assert sum(counts) == 1
