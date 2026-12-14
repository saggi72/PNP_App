"""SimLab main window: palette, canvas, properties, run panel, trace and validation."""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import (
    QDockWidget,
    QFileDialog,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QTabWidget,
    QToolBar,
)

from pnp_simlab.model.config_bridge import config_to_layout, layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.model.validation import validate_layout
from pnp_simlab.servers.line_server import SimContext
from pnp_simlab.ui.camera_view import CameraView
from pnp_simlab.ui.canvas import CanvasScene, CanvasView
from pnp_simlab.ui.fault_panel import FaultPanel
from pnp_simlab.ui.palette import PaletteWidget
from pnp_simlab.ui.plots import PlotsView
from pnp_simlab.ui.property_editor import PropertyEditor
from pnp_simlab.ui.results_view import ResultsView
from pnp_simlab.ui.run_panel import RunPanel
from pnp_simlab.ui.trace_view import TraceView
from pnp_simlab.ui.view3d_widget import View3DWidget
from pnp_studio.config.store import load_config, save_config

STATUS_MS = 200


class MainWindow(QMainWindow):
    """The SimLab window: drag components, edit properties, run and validate."""

    def __init__(self, layout: Layout | None = None) -> None:
        super().__init__()
        self.setWindowTitle("MS PnP SimLab")
        self.resize(1400, 900)
        self.scene = CanvasScene(self)
        self.view = CanvasView(self.scene, self)
        self.center_tabs = QTabWidget(self)
        self.center_tabs.addTab(self.view, "Mặt bằng 2D")
        self.setCentralWidget(self.center_tabs)
        self.palette = PaletteWidget(self)
        self.properties = PropertyEditor(self)
        self.properties.set_undo_stack(self.scene.undo_stack)
        self.issues = QListWidget(self)
        self.trace_view = TraceView(self)
        self.context = SimContext(layout if layout is not None else Layout(name="moi"))
        self.run_panel = RunPanel(self.context, lambda: self.scene.layout, self)
        self.run_panel.trace = self.trace_view.line_received.emit
        self.fault_panel = FaultPanel(self.context, self)
        self.camera_view = CameraView(self.context, self)
        self.plots_view = PlotsView(self.context, self)
        self.results_view = ResultsView(self.context, self)
        self.view3d = View3DWidget(layout if layout is not None else Layout(name="moi"), self)
        self.center_tabs.addTab(self.view3d, "3D")
        self._build_docks()
        self._build_toolbar()
        self._build_status_bar()
        self._connect()
        self.scene.set_layout(layout if layout is not None else Layout(name="moi"))
        self._revalidate()
        QTimer.singleShot(0, self._fit_canvas)

    def showEvent(self, event: object) -> None:
        super().showEvent(event)
        self._fit_canvas()

    def _fit_canvas(self) -> None:
        """Zoom the canvas so the whole work area is visible."""
        self.view.fitInView(
            self.scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio
        )

    def _build_docks(self) -> None:
        palette_dock = QDockWidget("Linh kiện", self)
        palette_dock.setWidget(self.palette)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, palette_dock)
        properties_dock = QDockWidget("Thuộc tính", self)
        properties_dock.setWidget(self.properties)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, properties_dock)
        self.bottom_tabs = QTabWidget(self)
        self.bottom_tabs.addTab(self.trace_view, "Trace")
        self.bottom_tabs.addTab(self.fault_panel, "Lỗi giả lập")
        self.bottom_tabs.addTab(self.camera_view, "Camera")
        self.bottom_tabs.addTab(self.plots_view, "Đồ thị")
        self.bottom_tabs.addTab(self.results_view, "Kết quả")
        self.bottom_tabs.addTab(self.issues, "Kiểm tra")
        bottom_dock = QDockWidget("Bảng dưới", self)
        bottom_dock.setWidget(self.bottom_tabs)
        bottom_dock.setMaximumHeight(320)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, bottom_dock)
        self.resizeDocks([bottom_dock], [260], Qt.Orientation.Vertical)
        self.resizeDocks([palette_dock, properties_dock], [220, 300], Qt.Orientation.Horizontal)

    def _build_toolbar(self) -> None:
        toolbar = QToolBar("Chính", self)
        self.addToolBar(toolbar)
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
        self.action_undo = self.scene.undo_stack.createUndoAction(self, "Hoàn tác")
        self.action_undo.setShortcut(QKeySequence.StandardKey.Undo)
        self.action_redo = self.scene.undo_stack.createRedoAction(self, "Làm lại")
        self.action_redo.setShortcut(QKeySequence.StandardKey.Redo)
        for action in (
            self.action_new,
            self.action_open,
            self.action_save,
            self.action_import,
            self.action_export,
            self.action_validate,
            self.action_undo,
            self.action_redo,
        ):
            toolbar.addAction(action)
        toolbar.addSeparator()
        toolbar.addWidget(self.run_panel)

    def _build_status_bar(self) -> None:
        self.status_label = QLabel("Sẵn sàng")
        self.statusBar().addWidget(self.status_label)
        self.ports_label = QLabel("Server: tắt")
        self.statusBar().addPermanentWidget(self.ports_label)
        self.sim_label = QLabel("t=0.00s")
        self.statusBar().addPermanentWidget(self.sim_label)
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(STATUS_MS)
        self._status_timer.timeout.connect(self._update_sim_status)
        self._status_timer.start()

    def _connect(self) -> None:
        self.action_new.triggered.connect(self.new_layout)
        self.action_open.triggered.connect(self.open_layout)
        self.action_save.triggered.connect(self.save_layout)
        self.action_import.triggered.connect(self.import_config)
        self.action_export.triggered.connect(self.export_config)
        self.action_validate.triggered.connect(self._revalidate)
        self.scene.selectionChanged.connect(self._selection_changed)
        self.scene.layout_changed.connect(self._revalidate)
        self.scene.layout_changed.connect(self._schedule_view3d_rebuild)
        self.properties.changed.connect(self._revalidate)
        self.scene.undo_stack.indexChanged.connect(self.properties.refresh_values)
        self.run_panel.servers_changed.connect(self._servers_changed)
        self.view3d.component_selected.connect(self._select_in_canvas)
        self._view3d_timer = QTimer(self)
        self._view3d_timer.setSingleShot(True)
        self._view3d_timer.setInterval(300)
        self._view3d_timer.timeout.connect(self._rebuild_view3d)

    def _servers_changed(self, active: bool) -> None:
        self.ports_label.setText(self.run_panel.ports_text() if active else "Server: tắt")
        if active:
            self.fault_panel.refresh()

    def _update_sim_status(self) -> None:
        if not self.context.loaded:
            self.sim_label.setText("t=0.00s")
            return
        world = self.context.world
        self.sim_label.setText(f"t={world.clock.sim_time:.2f}s · {world.clock.speed:g}×")

    def _layout_replaced(self) -> None:
        if self.run_panel.line is not None:
            self.run_panel.btn_server.setChecked(False)
            self.status_label.setText("Đã tắt server vì layout thay đổi — bật lại khi sẵn sàng")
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
        self.status_label.setText(f"Đã lưu {path}")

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
        self.status_label.setText(f"Đã xuất {path}")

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
        self.view3d.rebuild(self.scene.layout)

    def _revalidate(self) -> None:
        issues = validate_layout(self.scene.layout)
        self.issues.clear()
        for issue in issues:
            self.issues.addItem(f"[{issue.code}] {issue.message} — Cách sửa: {issue.fix}")
        if issues:
            self.status_label.setText(f"{len(issues)} vấn đề trong layout")
        else:
            self.status_label.setText("Layout hợp lệ")

    def closeEvent(self, event: object) -> None:
        self.run_panel.stop()
        self.camera_view.stop()
        self.plots_view.stop()
        self.results_view.stop()
        self.view3d.close()
        super().closeEvent(event)


def run_gui(layout_path: str | None = None) -> int:
    """Open the SimLab window and run the Qt event loop."""
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    layout = Layout.load(Path(layout_path)) if layout_path else None
    window = MainWindow(layout)
    window.show()
    return app.exec()
