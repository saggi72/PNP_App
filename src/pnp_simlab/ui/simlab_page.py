"""SimLab bench as an embeddable page: palette, canvas, properties, run panel.

The page holds everything the standalone SimLab window shows — 2D canvas, 3D
view, palette, property editor, run panel, fault panel, camera, plots, results,
trace and validation — laid out with splitters so it can live inside another
window (the unified app) as well as in the standalone window.
"""
from __future__ import annotations

import threading
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import (
    QFileDialog,
    QListWidget,
    QMessageBox,
    QSplitter,
    QStyle,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from pnp_simlab.model.config_bridge import config_to_layout, layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.model.validation import validate_layout
from pnp_simlab.scenario.runner import run_scenario
from pnp_simlab.scenario.scenario import Scenario, ScenarioResult
from pnp_simlab.servers.line_server import SimContext
from pnp_simlab.ui.camera_view import CameraView
from pnp_simlab.ui.canvas import CanvasScene, CanvasView
from pnp_simlab.ui.fault_panel import FaultPanel
from pnp_simlab.ui.model_gen_dialog import ModelGenDialog
from pnp_simlab.ui.palette import PaletteWidget
from pnp_simlab.ui.plots import PlotsView
from pnp_simlab.ui.property_editor import PropertyEditor
from pnp_simlab.ui.results_view import ResultsView
from pnp_simlab.ui.run_panel import RunPanel
from pnp_simlab.ui.trace_view import TraceView
from pnp_simlab.ui.view3d_widget import View3DWidget
from pnp_studio.config.store import load_config, save_config

STATUS_MS = 200
VIEW3D_MS = 20


class SimLabPage(QWidget):
    """The SimLab bench: drag components, edit properties, run and validate."""

    status_message = pyqtSignal(str)
    sim_status = pyqtSignal(str)

    def __init__(
        self,
        layout: Layout | None = None,
        parent: QWidget | None = None,
        context: SimContext | None = None,
    ) -> None:
        super().__init__(parent)
        self._layout = layout if layout is not None else Layout(name="moi")
        self.scene = CanvasScene(self)
        self.view = CanvasView(self.scene, self)
        self.center_tabs = QTabWidget(self)
        self.center_tabs.addTab(self.view, "Mặt bằng 2D")
        self.palette = PaletteWidget(self)
        self.properties = PropertyEditor(self)
        self.properties.set_undo_stack(self.scene.undo_stack)
        self.issues = QListWidget(self)
        self.trace_view = TraceView(self)
        self.context = context if context is not None else SimContext(self._layout)
        self.run_panel = RunPanel(self.context, lambda: self.scene.layout, self)
        self.run_panel.trace = self.trace_view.line_received.emit
        self.fault_panel = FaultPanel(self.context, self)
        self.camera_view = CameraView(self.context, self)
        self.plots_view = PlotsView(self.context, self)
        self.results_view = ResultsView(self.context, self)
        self.view3d = View3DWidget(self._layout, self)
        self.view3d.snap_mm = self.scene.snap_mm
        self.center_tabs.addTab(self.view3d, "3D")
        self.model_gen: ModelGenDialog | None = None
        self._build_layout()
        self._build_toolbar()
        self._connect()
        self.scene.set_layout(self._layout)
        self._revalidate()
        QTimer.singleShot(0, self._fit_canvas)

    def _build_layout(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.toolbar = QToolBar("Chính", self)
        outer.addWidget(self.toolbar)
        vertical = QSplitter(Qt.Orientation.Vertical, self)
        middle = QSplitter(Qt.Orientation.Horizontal, self)
        middle.addWidget(self.palette)
        middle.addWidget(self.center_tabs)
        middle.addWidget(self.properties)
        middle.setStretchFactor(0, 1)
        middle.setStretchFactor(1, 5)
        middle.setStretchFactor(2, 2)
        middle.setSizes([220, 900, 300])
        vertical.addWidget(middle)
        self.bottom_tabs = QTabWidget(self)
        self.bottom_tabs.addTab(self.trace_view, "Trace")
        self.bottom_tabs.addTab(self.fault_panel, "Lỗi giả lập")
        self.bottom_tabs.addTab(self.camera_view, "Camera")
        self.bottom_tabs.addTab(self.plots_view, "Đồ thị")
        self.bottom_tabs.addTab(self.results_view, "Kết quả")
        self.bottom_tabs.addTab(self.issues, "Kiểm tra")
        self.bottom_tabs.setMaximumHeight(320)
        vertical.addWidget(self.bottom_tabs)
        vertical.setStretchFactor(0, 5)
        vertical.setStretchFactor(1, 1)
        vertical.setSizes([600, 260])
        outer.addWidget(vertical, 1)

    def _build_toolbar(self) -> None:
        self.action_new = QAction("Mới", self)
        self.action_new.setShortcut(QKeySequence.StandardKey.New)
        self.action_new.setToolTip("Tạo layout trống mới")
        self.action_open = QAction("Mở", self)
        self.action_open.setShortcut(QKeySequence.StandardKey.Open)
        self.action_open.setToolTip("Mở layout từ file YAML")
        self.action_save = QAction("Lưu", self)
        self.action_save.setShortcut(QKeySequence.StandardKey.Save)
        self.action_save.setToolTip("Lưu layout ra file YAML")
        self.action_import = QAction("Nhập từ cấu hình app", self)
        self.action_import.setToolTip("Dựng layout từ cấu hình máy của MS PnP Studio")
        self.action_export = QAction("Xuất cấu hình app", self)
        self.action_export.setToolTip("Xuất cấu hình máy cho MS PnP Studio từ layout này")
        self.action_validate = QAction("Kiểm tra", self)
        self.action_validate.setToolTip("Kiểm tra hợp lệ của layout và liệt kê cách sửa")
        self.action_models = QAction("Sinh mô hình 3D", self)
        self.action_models.setToolTip(
            "Sinh mô hình GLB/STL cho view 3D (tools/pnp_models) ngay trong app"
        )
        self.action_scenario = QAction("Chạy kịch bản", self)
        self.action_scenario.setToolTip("Chạy một kịch bản tự động trong scenarios/")
        self.action_undo = self.scene.undo_stack.createUndoAction(self, "Hoàn tác")
        self.action_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self.action_redo = self.scene.undo_stack.createRedoAction(self, "Làm lại")
        self.action_redo.setShortcut(QKeySequence.StandardKey.Redo)
        icons = {
            self.action_new: QStyle.StandardPixmap.SP_FileIcon,
            self.action_open: QStyle.StandardPixmap.SP_DirOpenIcon,
            self.action_save: QStyle.StandardPixmap.SP_DialogSaveButton,
            self.action_import: QStyle.StandardPixmap.SP_ArrowDown,
            self.action_export: QStyle.StandardPixmap.SP_ArrowUp,
            self.action_validate: QStyle.StandardPixmap.SP_DialogApplyButton,
            self.action_models: QStyle.StandardPixmap.SP_FileDialogContentsView,
            self.action_scenario: QStyle.StandardPixmap.SP_MediaPlay,
            self.action_undo: QStyle.StandardPixmap.SP_ArrowBack,
            self.action_redo: QStyle.StandardPixmap.SP_ArrowForward,
        }
        for action, icon in icons.items():
            action.setIcon(self.style().standardIcon(icon))
        for action in (
            self.action_new,
            self.action_open,
            self.action_save,
            self.action_import,
            self.action_export,
            self.action_validate,
            self.action_models,
            self.action_scenario,
            self.action_undo,
            self.action_redo,
        ):
            self.toolbar.addAction(action)
        self.toolbar.addSeparator()
        self.toolbar.addWidget(self.run_panel)

    def _connect(self) -> None:
        self.action_new.triggered.connect(self.new_layout)
        self.action_open.triggered.connect(self.open_layout)
        self.action_save.triggered.connect(self.save_layout)
        self.action_import.triggered.connect(self.import_config)
        self.action_export.triggered.connect(self.export_config)
        self.action_validate.triggered.connect(self._revalidate)
        self.action_models.triggered.connect(self.open_model_gen)
        self.action_scenario.triggered.connect(self.run_scenario_dialog)
        self.scene.selectionChanged.connect(self._selection_changed)
        self.scene.layout_changed.connect(self._revalidate)
        self.scene.layout_changed.connect(self._schedule_view3d_rebuild)
        self.properties.changed.connect(self._revalidate)
        self.scene.undo_stack.indexChanged.connect(self.properties.refresh_values)
        self.run_panel.servers_changed.connect(self._servers_changed)
        self.view3d.component_selected.connect(self._select_in_canvas)
        self.view3d.component_dropped.connect(self._drop_from_3d)
        self.view3d.component_moved.connect(self.scene.move_component)
        self.view3d.coordinates_edited.connect(self.scene.move_component)
        self.scene.undo_stack.indexChanged.connect(self._schedule_view3d_rebuild)
        self._view3d_timer = QTimer(self)
        self._view3d_timer.setSingleShot(True)
        self._view3d_timer.setInterval(300)
        self._view3d_timer.timeout.connect(self._rebuild_view3d)
        self._view3d_update_timer = QTimer(self)
        self._view3d_update_timer.setInterval(VIEW3D_MS)
        self._view3d_update_timer.timeout.connect(self._update_view3d)
        self._view3d_update_timer.start()
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(STATUS_MS)
        self._status_timer.timeout.connect(self._update_sim_status)
        self._status_timer.start()

    def showEvent(self, event: object) -> None:
        super().showEvent(event)
        self._fit_canvas()

    def _fit_canvas(self) -> None:
        """Zoom the canvas so the whole work area is visible."""
        self.view.fitInView(
            self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio
        )

    def _servers_changed(self, active: bool) -> None:
        self.status_message.emit(self.run_panel.ports_text() if active else "Server: tắt")
        if active:
            self.fault_panel.refresh()

    def _update_sim_status(self) -> None:
        if not self.context.loaded:
            self.sim_status.emit("t=0.00s")
            return
        world = self.context.world
        self.sim_status.emit(f"t={world.clock.sim_time:.2f}s · {world.clock.speed:g}×")

    def _layout_replaced(self) -> None:
        if self.run_panel.line is not None:
            self.run_panel.btn_server.setChecked(False)
            self.status_message.emit(
                "Đã tắt server vì layout thay đổi — bật lại khi sẵn sàng"
            )
        self._revalidate()
        self._fit_canvas()
        self.view3d.rebuild(self.scene.layout)

    def new_layout(self) -> None:
        """Start an empty layout."""
        self.scene.set_layout(Layout(name="moi"))
        self._layout_replaced()

    def open_layout(self) -> None:
        """Open a layout YAML file."""
        path, _ = QFileDialog.getOpenFileName(self, "Mở layout", "", "YAML (*.yaml *.yml)")
        if not path:
            return
        try:
            layout = Layout.load(Path(path))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Mở layout thất bại", str(exc))
            return
        self.scene.set_layout(layout)
        self._layout_replaced()

    def save_layout(self) -> None:
        """Save the current layout as YAML."""
        path, _ = QFileDialog.getSaveFileName(self, "Lưu layout", "", "YAML (*.yaml *.yml)")
        if not path:
            return
        self.scene.layout.save(Path(path))
        self.status_message.emit(f"Đã lưu {path}")

    def import_config(self) -> None:
        """Build a layout from the app's machine config."""
        path, _ = QFileDialog.getOpenFileName(self, "Nhập cấu hình app", "", "YAML (*.yaml *.yml)")
        if not path:
            return
        try:
            cfg = load_config(Path(path))
            layout = config_to_layout(cfg)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Nhập cấu hình thất bại", str(exc))
            return
        self.scene.set_layout(layout)
        self._layout_replaced()

    def export_config(self) -> None:
        """Export the layout as the app's machine config."""
        path, _ = QFileDialog.getSaveFileName(self, "Xuất cấu hình app", "", "YAML (*.yaml *.yml)")
        if not path:
            return
        try:
            cfg = layout_to_config(self.scene.layout)
            save_config(cfg, Path(path))
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Xuất cấu hình thất bại", str(exc))
            return
        self.status_message.emit(f"Đã xuất {path}")

    def _selection_changed(self) -> None:
        items = self.scene.selectedItems()
        component = None
        for item in items:
            candidate = getattr(item, "component", None)
            if candidate is not None:
                component = candidate
                break
        self.properties.set_component(component)
        self.view3d.select_component(component.id if component is not None else None)

    def open_model_gen(self) -> None:
        """Open the integrated model generation dialog."""
        if self.model_gen is None:
            self.model_gen = ModelGenDialog(self)
            self.model_gen.generation_finished.connect(self._models_generated)
        self.model_gen.show()
        self.model_gen.raise_()
        self.model_gen.activateWindow()

    def run_scenario_path(self, path: Path) -> ScenarioResult:
        """Run one scenario file and log its checks to the trace view."""
        scenario = Scenario.load(path)
        self.trace_view.line_received.emit(0.0, "scenario", f"Chạy kịch bản {scenario.name}")
        result = run_scenario(scenario, path.parent)
        for name, ok, detail in result.checks:
            status = "ĐẠT" if ok else "LỖI"
            self.trace_view.line_received.emit(
                0.0, "scenario", f"[{status}] {name}: {detail}"
            )
        verdict = "ĐẠT" if result.passed else "LỖI"
        self.trace_view.line_received.emit(
            0.0,
            "scenario",
            f"Kết quả {scenario.name}: {verdict} · {result.placements} linh kiện",
        )
        return result

    def run_scenario_dialog(self) -> None:
        """Pick a scenario YAML and run it in a background thread."""
        scenarios_dir = Path(__file__).resolve().parents[3] / "scenarios"
        path, _ = QFileDialog.getOpenFileName(
            self, "Chạy kịch bản", str(scenarios_dir), "YAML (*.yaml *.yml)"
        )
        if not path:
            return
        thread = threading.Thread(
            target=self.run_scenario_path, args=(Path(path),), daemon=True
        )
        thread.start()

    def _models_generated(self, code: int) -> None:
        """Rebuild the 3D view after new model files were written."""
        if code != 0:
            self.status_message.emit(
                "Sinh mô hình 3D kết thúc với lỗi — xem log trong hộp thoại"
            )
            return
        self.view3d.rebuild(self.scene.layout)
        self.status_message.emit("Đã sinh mô hình 3D — view 3D dựng lại")

    def _select_in_canvas(self, name: str) -> None:
        """Select the 2D item of a component picked in the 3D view."""
        for item in self.scene.items():
            component = getattr(item, "component", None)
            if component is not None and component.id == name:
                self.scene.clearSelection()
                item.setSelected(True)
                return

    def _schedule_view3d_rebuild(self) -> None:
        self._view3d_timer.start()

    def _rebuild_view3d(self) -> None:
        # The debounce timer can fire while the window is being torn down.
        if sip.isdeleted(self.view3d):
            return
        try:
            self.view3d.rebuild(self.scene.layout, keep_view=True)
        except RuntimeError:  # a child widget was already deleted during teardown
            return

    def _drop_from_3d(self, kind: str, x_mm: float, y_mm: float) -> None:
        """Add a component dropped on the 3D table and select it."""
        item = self.scene.drop_component(kind, x_mm, y_mm)
        self._select_in_canvas(item.component.id)

    def _update_view3d(self) -> None:
        """Animate the 3D view from the running world."""
        if not self.context.loaded:
            return
        self.view3d.update_from_world(self.context.world)
        self.view3d.record_frame()

    def _revalidate(self) -> None:
        issues = validate_layout(self.scene.layout)
        self.issues.clear()
        for issue in issues:
            self.issues.addItem(f"[{issue.code}] {issue.message} — Cách sửa: {issue.fix}")
        if issues:
            self.status_message.emit(f"{len(issues)} vấn đề trong layout")
        else:
            self.status_message.emit("Layout hợp lệ")

    def stop(self) -> None:
        """Stop every timer and server; called when the page goes away."""
        self._view3d_update_timer.stop()
        self._status_timer.stop()
        self._view3d_timer.stop()
        self.run_panel.stop()
        self.camera_view.stop()
        self.plots_view.stop()
        self.results_view.stop()
        self.view3d.close()
