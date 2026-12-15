"""PnP operation screen: the main operator HMI (connection, map, log, placements, DRO, jog).

Three columns on one screen, OpenPnP-like dense flat panels. Everything goes
through :class:`MachineController` and the shared :class:`JobRunner` / job
table, so this page, the Job page and the Run page show the same job.
"""
from __future__ import annotations

import html
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QImage, QMouseEvent, QPainter, QPaintEvent, QPen, QPixmap
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from pnp_app.camera import CameraSource, find_bright_blob
from pnp_app.hmi import (
    JOG_ROTATION_DEG,
    JOG_STEPS_MM,
    CanvasMapper,
    grid_lines,
    log_line,
    machine_area,
    part_state,
    placed_count,
)
from pnp_app.kicad_pos import read_placement_text
from pnp_app.ui.job_page import JobPage, JobRunner
from pnp_app.ui.safety import Confirm, always_confirm
from pnp_simlab.model.components import PcbTable, TapeFeeder
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.config.profile import MachineProfile
from pnp_studio.config.schema import MachineConfig
from pnp_studio.hal.gcode_driver import GcodeMotionDriver
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.transport.ports import list_serial_ports
from pnp_studio.ui.qt_bridge import QtEventBridge
from pnp_studio.ui.theme import Palette, current_palette

TABLE_COLUMNS = ("Ký hiệu", "Giá trị", "Footprint", "Feeder", "X", "Y", "Góc", "Trạng thái")
BAUD_RATES = ("115200", "250000", "57600", "38400", "19200", "9600")
MAX_LOG_LINES = 1000
CAMERA_FPS = 4
SCAN_MOVE_TIMEOUT_S = 60.0
MOTION_STATES = frozenset({"CONNECTED", "IDLE"})
JOG_STATES = frozenset({"IDLE"})
SAMPLE_PCB = (
    ("10k", "f1", "0603", 20.0, 20.0, 0.0),
    ("100n", "f1", "0603", 35.0, 20.0, 90.0),
    ("1k", "f1", "0603", 50.0, 30.0, 0.0),
    ("4.7u", "f1", "0603", 65.0, 45.0, 180.0),
)


def _panel(parent: QWidget, title: str) -> tuple[QFrame, QVBoxLayout, QLabel]:
    frame = QFrame(parent)
    frame.setObjectName("hmiPanel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(0, 0, 0, 6)
    layout.setSpacing(6)
    header = QLabel(title, frame)
    header.setObjectName("hmiHeader")
    header.setMinimumWidth(0)
    header.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    layout.addWidget(header)
    return frame, layout, header


def _compact(button: QPushButton) -> None:
    """Let a long label shrink with the column instead of widening the page."""
    button.setMinimumWidth(0)
    policy = button.sizePolicy()
    policy.setHorizontalPolicy(QSizePolicy.Policy.Ignored)
    button.setSizePolicy(policy)
    button.setToolTip(button.toolTip() or button.text())


def _set_flag(button: QPushButton, name: str, value: bool) -> None:
    button.setProperty(name, "true" if value else "false")
    button.style().unpolish(button)
    button.style().polish(button)


class MachineMap(QWidget):
    """Top view: feeder bank, PCB grid, fiducials, placements and the nozzle crosshair."""

    clicked = pyqtSignal(float, float)

    def __init__(self, page: OperationPage) -> None:
        super().__init__(page)
        self.page = page
        self.setMinimumSize(240, 150)
        self.head = (0.0, 0.0)
        self.vacuum_on = False
        self.carrying = ""

    def mapper(self) -> CanvasMapper:
        x0, y0, x1, y1 = self.page.map_area()
        return CanvasMapper(x0, y0, x1, y1, float(self.width()), float(self.height()))

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        x, y = self.mapper().to_machine(event.position().x(), event.position().y())
        self.clicked.emit(x, y)

    def paintEvent(self, _event: QPaintEvent | None) -> None:
        p: Palette = current_palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor(p.canvas))
        mapper = self.mapper()
        x0, y0, x1, y1 = self.page.map_area()
        small = QFont("Consolas", 7)
        painter.setFont(small)
        # Grid every 10 mm over the travel (labels every 50 mm).
        grid_pen = QPen(QColor(p.border))
        for gx in grid_lines(max(x0, 0.0), x1, 10.0):
            a, b = mapper.to_canvas(gx, y0), mapper.to_canvas(gx, y1)
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(*a), QPointF(*b))
            if gx % 50 == 0:
                painter.setPen(QColor(p.muted))
                painter.drawText(QPointF(a[0] + 2, a[1] - 2), f"{gx:g}")
        for gy in grid_lines(y0, y1, 10.0):
            a, b = mapper.to_canvas(max(x0, 0.0), gy), mapper.to_canvas(x1, gy)
            painter.setPen(grid_pen)
            painter.drawLine(QPointF(*a), QPointF(*b))
            if gy % 50 == 0:
                painter.setPen(QColor(p.muted))
                painter.drawText(QPointF(a[0] + 2, a[1] - 2), f"{gy:g}")
        # Feeder bank and slots.
        bank_tl = mapper.to_canvas(x0, y1)
        bank_br = mapper.to_canvas(min(0.0, x1), y0)
        painter.setPen(QPen(QColor(p.border)))
        painter.setBrush(QColor(p.card))
        painter.drawRect(QRectF(QPointF(*bank_tl), QPointF(*bank_br)))
        for index, (feeder_id, part, fx, fy) in enumerate(self.page.feeder_slots()):
            cx, cy = mapper.to_canvas(fx, fy)
            painter.setBrush(QColor(p.button))
            painter.drawRect(QRectF(cx - 14, cy - 6, 28, 12))
            painter.setPen(QColor(p.text))
            painter.drawText(QPointF(cx - 13, cy + 4), f"F{index + 1} {part}"[:10])
            painter.setPen(QPen(QColor(p.border)))
            del feeder_id
        # PCB outline and fiducials.
        board = self.page.pcb_rect()
        if board is not None:
            bx0, by0, bx1, by1 = board
            tl, br = mapper.to_canvas(bx0, by1), mapper.to_canvas(bx1, by0)
            painter.setPen(QPen(QColor(p.ok), 1.5))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(QRectF(QPointF(*tl), QPointF(*br)))
        painter.setPen(QPen(QColor(p.warn), 1.5))
        for fx, fy in self.page.fiducials():
            cx, cy = mapper.to_canvas(fx, fy)
            painter.drawEllipse(QPointF(cx, cy), 4, 4)
        # Placements coloured by state, rotated by their angle.
        colors = {"accent": p.accent, "warn": p.warn, "ok": p.ok, "danger": p.danger,
                  "muted": p.muted}
        selected = self.page.table.currentRow()
        for row, (x, y, angle, state) in enumerate(self.page.placements()):
            _label, key = part_state(state)
            color = QColor(p.warn if row == selected else colors[key])
            cx, cy = mapper.to_canvas(x, y)
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(-angle)
            painter.setPen(QPen(color))
            painter.setBrush(color)
            painter.drawRect(QRectF(-4, -2.5, 8, 5))
            painter.restore()
        # Nozzle crosshair: red while the vacuum is on.
        hx, hy = mapper.to_canvas(*self.head)
        head_color = QColor(p.danger if self.vacuum_on else p.ok)
        painter.setPen(QPen(head_color, 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(hx, hy), 9, 9)
        painter.drawLine(QPointF(hx - 14, hy), QPointF(hx + 14, hy))
        painter.drawLine(QPointF(hx, hy - 14), QPointF(hx, hy + 14))
        if self.carrying:
            painter.drawText(QPointF(hx + 12, hy - 10), self.carrying)
        painter.end()


class OperationPage(QWidget):
    """Main operator screen of the PnP machine."""

    estop_requested = pyqtSignal()
    port_changed = pyqtSignal(str, int)
    log_signal = pyqtSignal(str, str)
    camera_frame = pyqtSignal(QImage)
    camera_error = pyqtSignal(str)
    fiducial_scanned = pyqtSignal(int, float, float, float, float)

    def __init__(
        self,
        controller: MachineController,
        bridge: QtEventBridge,
        context: SimContext,
        job_page: JobPage,
        runner: JobRunner,
        profile: Callable[[], MachineProfile],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.context = context
        self.job_page = job_page
        self.runner = runner
        self.profile = profile
        self.confirm: Confirm = always_confirm
        self.jog_step = JOG_STEPS_MM[1]
        self._states: list[str] = []
        self._checks_ok = True
        self._checks_reason = ""
        self._state = "DISCONNECTED"
        self._running = False
        self._outputs: dict[str, bool] = {}
        self._driver: GcodeMotionDriver | None = None
        self.camera_source: CameraSource | None = None
        self.last_frame: QImage | None = None
        self._camera_stop = threading.Event()
        self._camera_thread: threading.Thread | None = None
        self._build_ui()
        self.camera_frame.connect(self._show_frame)
        self.camera_error.connect(self.camera_label.setText)
        self.fiducial_scanned.connect(self._on_fiducial_scanned)
        self.set_camera_source(None)
        self.log_signal.connect(self._append_log)
        bridge.state_changed.connect(self._on_state)
        bridge.position_changed.connect(self._on_position)
        bridge.error_raised.connect(lambda code, detail: self.log("!", f"{code}: {detail}"))
        runner.started.connect(self._on_started)
        runner.step_state.connect(self._on_step_state)
        runner.finished.connect(self._on_finished)
        runner.paused_changed.connect(lambda _p: self._update_buttons())
        job_page.table.model().rowsInserted.connect(lambda *_a: self._schedule_reload())
        job_page.table.model().rowsRemoved.connect(lambda *_a: self._schedule_reload())
        job_page.table.itemChanged.connect(lambda *_a: self._schedule_reload())
        self._reload_timer = QTimer(self)
        self._reload_timer.setSingleShot(True)
        self._reload_timer.setInterval(100)
        self._reload_timer.timeout.connect(self.reload_table)
        self.refresh_profile()
        self.reload_table()
        self._update_buttons()

    # -- layout ---------------------------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(4, 4, 4, 4)
        outer.setSpacing(4)
        outer.addLayout(self._build_top_bar())
        columns = QHBoxLayout()
        columns.setSpacing(4)
        columns.addLayout(self._build_left(), 4)
        columns.addWidget(self._build_middle(), 4)
        right = self._build_right()
        right.setFixedWidth(330)
        columns.addWidget(right)
        outer.addLayout(columns, 1)

    def _build_top_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.addWidget(QLabel("Cổng:", self))
        self.port_combo = QComboBox(self)
        self.port_combo.setMinimumWidth(140)
        self.port_combo.setEditable(True)
        bar.addWidget(self.port_combo)
        self.btn_ports = QPushButton("↻", self)
        self.btn_ports.setToolTip("Quét lại cổng COM")
        self.btn_ports.clicked.connect(self.refresh_ports)
        bar.addWidget(self.btn_ports)
        bar.addWidget(QLabel("Baud:", self))
        self.baud_combo = QComboBox(self)
        self.baud_combo.addItems(BAUD_RATES)
        bar.addWidget(self.baud_combo)
        self.btn_connect = QPushButton("Kết nối", self)
        self.btn_connect.clicked.connect(self.toggle_connection)
        bar.addWidget(self.btn_connect)
        self.badge = QLabel("● NGẮT KẾT NỐI", self)
        self.badge.setObjectName("hmiBadgeBad")
        bar.addWidget(self.badge)
        bar.addStretch(1)
        self.btn_estop = QPushButton("E-STOP", self)
        self.btn_estop.setObjectName("danger")
        self.btn_estop.setMinimumSize(140, 40)
        self.btn_estop.setToolTip("Dừng khẩn cấp (cùng nút E-STOP đầu cửa sổ, phím Esc)")
        self.btn_estop.clicked.connect(self.estop_requested.emit)
        bar.addWidget(self.btn_estop)
        return bar

    def _build_left(self) -> QVBoxLayout:
        column = QVBoxLayout()
        column.setSpacing(4)
        frame, layout, header = _panel(self, "Bản đồ bàn máy: Feeder Bank & Vùng PCB")
        self.map_header = header
        self.camera_mode = "DOWN CAM"
        self.canvas = MachineMap(self)
        self.canvas.clicked.connect(self.move_to_point)
        self.camera_label = QLabel("Camera chưa có hình", frame)
        self.camera_label.setObjectName("hmiLog")
        self.camera_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.camera_label.setMinimumSize(240, 150)
        self.camera_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Ignored)
        self.map_stack = QStackedWidget(frame)
        self.map_stack.addWidget(self.canvas)
        self.map_stack.addWidget(self.camera_label)
        layout.addWidget(self.map_stack, 1)
        buttons = QGridLayout()
        self.btn_cam_down = QPushButton("Camera Nhìn Xuống", frame)
        self.btn_cam_up = QPushButton("Camera Nhìn Lên", frame)
        self.btn_scan_fid = QPushButton("Quét Fiducial", frame)
        self.btn_cam_down.clicked.connect(lambda: self.set_camera_mode("DOWN CAM"))
        self.btn_cam_up.clicked.connect(lambda: self.set_camera_mode("UP CAM"))
        self.btn_scan_fid.clicked.connect(self.scan_fiducial)
        buttons.addWidget(self.btn_cam_down, 0, 0)
        buttons.addWidget(self.btn_cam_up, 0, 1)
        buttons.addWidget(self.btn_scan_fid, 0, 2)
        self.btn_camera_live = QPushButton("Camera trực tiếp", frame)
        self.btn_camera_live.setCheckable(True)
        self.btn_camera_live.toggled.connect(self.toggle_camera)
        buttons.addWidget(self.btn_camera_live, 0, 3)
        for button in (self.btn_cam_down, self.btn_cam_up, self.btn_scan_fid, self.btn_camera_live):
            _compact(button)
        layout.addLayout(buttons)
        column.addWidget(frame, 3)
        log_frame, log_layout, _ = _panel(self, "Nhật ký G-code & Hệ thống")
        self.log_view = QTextEdit(log_frame)
        self.log_view.setObjectName("hmiLog")
        self.log_view.setReadOnly(True)
        self.log_view.document().setMaximumBlockCount(MAX_LOG_LINES)
        log_layout.addWidget(self.log_view, 1)
        log_buttons = QHBoxLayout()
        self.btn_log_clear = QPushButton("Xóa", log_frame)
        self.btn_log_clear.clicked.connect(self.log_view.clear)
        self.btn_log_export = QPushButton("Xuất…", log_frame)
        self.btn_log_export.clicked.connect(self.export_log_dialog)
        log_buttons.addStretch(1)
        log_buttons.addWidget(self.btn_log_clear)
        log_buttons.addWidget(self.btn_log_export)
        log_layout.addLayout(log_buttons)
        column.addWidget(log_frame, 2)
        return column

    def _build_middle(self) -> QFrame:
        frame, layout, header = _panel(self, "Danh sách tọa độ linh kiện (Placement/Centroid)")
        self.table_header = header
        tools = QHBoxLayout()
        self.btn_load = QPushButton("Nạp file .CSV / .POS", frame)
        self.btn_load.clicked.connect(self.load_dialog)
        self.btn_sample = QPushButton("Tải mẫu PCB", frame)
        self.btn_sample.clicked.connect(self.load_sample)
        self.btn_reset = QPushButton("Đặt lại trạng thái", frame)
        self.btn_reset.clicked.connect(self.reset_states)
        for button in (self.btn_load, self.btn_sample, self.btn_reset):
            _compact(button)
            tools.addWidget(button)
        layout.addLayout(tools)
        self.table = QTableWidget(0, len(TABLE_COLUMNS), frame)
        self.table.setObjectName("hmiTable")
        self.table.setHorizontalHeaderLabels(TABLE_COLUMNS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setMinimumSectionSize(30)
        self.table.setMinimumWidth(240)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.currentCellChanged.connect(lambda *_a: self.canvas.update())
        self.table.cellDoubleClicked.connect(lambda row, _c: self.move_to_row(row))
        layout.addWidget(self.table, 1)
        run = QGridLayout()
        self.btn_auto = QPushButton("Chạy tự động", frame)
        self.btn_auto.setObjectName("primary")
        self.btn_auto.clicked.connect(lambda: self.start(step_mode=False))
        self.btn_step = QPushButton("Gắp từng con (Step)", frame)
        self.btn_step.clicked.connect(self.step)
        self.btn_pause = QPushButton("Tạm dừng", frame)
        self.btn_pause.clicked.connect(self.toggle_pause)
        self.btn_stop = QPushButton("Dừng", frame)
        self.btn_stop.clicked.connect(self.runner.stop)
        for index, button in enumerate(
            (self.btn_auto, self.btn_step, self.btn_pause, self.btn_stop)
        ):
            button.setMinimumHeight(40)
            run.addWidget(button, index // 2, index % 2)
        layout.addLayout(run)
        return frame

    def _build_right(self) -> QWidget:
        holder = QWidget(self)
        column = QVBoxLayout(holder)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        dro_frame, dro_layout, _ = _panel(holder, "Tọa độ (DRO)")
        grid = QGridLayout()
        self.dro: dict[str, QLabel] = {}
        for index, name in enumerate(("X", "Y", "Z", "C")):
            caption = QLabel(name, dro_frame)
            value = QLabel("0.000", dro_frame)
            value.setObjectName("dro")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            row, pair = divmod(index, 2)
            grid.addWidget(caption, row, pair * 2)
            grid.addWidget(value, row, pair * 2 + 1)
            self.dro[name] = value
        dro_layout.addLayout(grid)
        column.addWidget(dro_frame)

        step_frame, step_layout, _ = _panel(holder, "Bước nhảy (mm)")
        steps = QHBoxLayout()
        self.step_buttons: dict[float, QPushButton] = {}
        for value in JOG_STEPS_MM:
            button = QPushButton(f"{value:g}", step_frame)
            button.clicked.connect(lambda _=False, v=value: self.set_jog_step(v))
            steps.addWidget(button)
            self.step_buttons[value] = button
        step_layout.addLayout(steps)
        column.addWidget(step_frame)

        jog_frame, jog_layout, _ = _panel(holder, "Điều khiển thủ công (Jog)")
        jog = QGridLayout()
        self.jog_buttons: dict[str, QPushButton] = {}
        layout_cells = {
            "Y+": (0, 1), "X-": (1, 0), "HOME": (1, 1), "X+": (1, 2), "Y-": (2, 1),
            "Z+": (0, 2), "Z-": (2, 2), "C-": (0, 0), "C+": (2, 0),
        }
        labels = {"C-": f"C- {JOG_ROTATION_DEG:g}°", "C+": f"C+ {JOG_ROTATION_DEG:g}°"}
        for key, (row, col) in layout_cells.items():
            button = QPushButton(labels.get(key, key), jog_frame)
            button.setMinimumHeight(40)
            if key == "HOME":
                button.clicked.connect(self.home)
            else:
                button.clicked.connect(lambda _=False, k=key: self.jog(k))
            jog.addWidget(button, row, col)
            self.jog_buttons[key] = button
        jog_layout.addLayout(jog)
        column.addWidget(jog_frame)

        io_frame, io_layout, _ = _panel(holder, "Đầu hút & Đèn soi")
        self.btn_vacuum = QPushButton("Bơm hút: OFF", io_frame)
        self.btn_vacuum.clicked.connect(self.toggle_vacuum)
        self.btn_blow = QPushButton("Thổi nhả", io_frame)
        self.btn_blow.clicked.connect(self.blow)
        self.btn_led = QPushButton("Đèn LED camera: OFF", io_frame)
        self.btn_led.clicked.connect(self.toggle_led)
        for button in (self.btn_vacuum, self.btn_blow, self.btn_led):
            button.setMinimumHeight(36)
            io_layout.addWidget(button)
        column.addWidget(io_frame)
        column.addStretch(1)
        self.set_jog_step(self.jog_step)
        return holder

    # -- profile, ports, connection ---------------------------------------------------
    def cfg(self) -> MachineConfig:
        return self.controller.config

    def refresh_profile(self) -> None:
        """Reload ports, outputs and driver hooks after a profile change."""
        profile = self.profile()
        gcode = profile.driver == "gcode"
        self.refresh_ports()
        self.port_combo.setEnabled(gcode)
        self.baud_combo.setEnabled(gcode)
        self.btn_ports.setEnabled(gcode)
        self.baud_combo.setCurrentText(str(profile.serial.baud))
        has_camera = profile.camera.top or profile.camera.bottom
        tip = "" if has_camera else "Hồ sơ máy không có camera"
        for button in (self.btn_cam_down, self.btn_cam_up):
            button.setEnabled(has_camera)
            button.setToolTip(tip or "Đổi chế độ camera hiển thị trên bản đồ")
        self.btn_scan_fid.setToolTip(
            "Đưa đầu máy tới fiducial đầu tiên của bàn PCB; đo và căn chỉnh ở trang Job"
        )
        self.btn_led.setEnabled(self.led_output() != "")
        self.btn_led.setToolTip("" if self.led_output() else "Hồ sơ máy chưa khai báo đầu ra 'led'")
        self._attach_driver()
        self.canvas.update()

    def refresh_ports(self) -> None:
        profile = self.profile()
        current = self.port_combo.currentText() or profile.serial.port
        self.port_combo.clear()
        if profile.driver != "gcode":
            self.port_combo.addItem("SimLab (trực tiếp)")
            return
        devices = [port.device for port in list_serial_ports()]
        if profile.serial.port and profile.serial.port not in devices:
            devices.insert(0, profile.serial.port)
        self.port_combo.addItems(devices)
        self.port_combo.setCurrentText(current)

    def _attach_driver(self) -> None:
        if self._driver is not None and self._on_driver_line in self._driver.listeners:
            self._driver.listeners.remove(self._on_driver_line)
        driver = self.controller.driver
        self._driver = driver if isinstance(driver, GcodeMotionDriver) else None
        if self._driver is not None:
            self._driver.listeners.append(self._on_driver_line)

    def detach(self) -> None:
        """Stop the camera and stop listening to the driver (window closing)."""
        self.stop_camera()
        if self._driver is not None and self._on_driver_line in self._driver.listeners:
            self._driver.listeners.remove(self._on_driver_line)
        self._driver = None

    def _on_driver_line(self, direction: str, line: str) -> None:
        self.log_signal.emit(direction, line)  # driver thread -> UI thread

    def toggle_connection(self) -> None:
        if self._state == "DISCONNECTED":
            profile = self.profile()
            if profile.driver == "gcode":
                port = self.port_combo.currentText().strip()
                baud = int(self.baud_combo.currentText())
                if (port, baud) != (profile.serial.port, profile.serial.baud):
                    self.port_changed.emit(port, baud)
            self.log("i", "Kết nối…")
            self.controller.connect()
        elif self._state in MOTION_STATES:
            self.log("i", "Ngắt kết nối")
            self.controller.disconnect()

    # -- log ------------------------------------------------------------------------------
    def log(self, direction: str, text: str) -> None:
        """Append one timestamped line to the operation log."""
        self._append_log(direction, text)

    def _append_log(self, direction: str, text: str) -> None:
        line, kind = log_line(direction, text)
        p = current_palette()
        color = {"sent": p.dro, "reply": p.text, "error": p.danger, "info": p.muted}[kind]
        self.log_view.append(f'<span style="color:{color}">{html.escape(line)}</span>')

    def export_log(self, path: Path) -> Path:
        path.write_text(self.log_view.toPlainText(), encoding="utf-8")
        return path

    def export_log_dialog(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Xuất nhật ký", "nhat_ky.txt", "Text (*.txt)")
        if path:
            self.export_log(Path(path))

    # -- map data -------------------------------------------------------------------------
    def map_area(self) -> tuple[float, float, float, float]:
        axes = {axis.name: axis for axis in self.cfg().axes}
        x = axes.get("X")
        y = axes.get("Y")
        x_limits = (x.soft_min_mm, x.soft_max_mm) if x else (0.0, 100.0)
        y_limits = (y.soft_min_mm, y.soft_max_mm) if y else (0.0, 100.0)
        return machine_area(x_limits, y_limits)

    def feeder_slots(self) -> list[tuple[str, str, float, float]]:
        """(id, part, x, y) of each feeder, shown in the bank strip left of X=0."""
        feeders = [c for c in self.context.layout.components if isinstance(c, TapeFeeder)]
        x0, y0, _x1, y1 = self.map_area()
        result = []
        count = max(len(feeders), 1)
        for index, feeder in enumerate(feeders):
            y = y1 - (index + 0.5) * (y1 - y0) / max(count, 8)
            result.append((feeder.id, feeder.part_code, x0 / 2.0, y))
        return result

    def _table(self) -> PcbTable | None:
        return next(
            (c for c in self.context.layout.components if isinstance(c, PcbTable)), None
        )

    def pcb_rect(self) -> tuple[float, float, float, float] | None:
        """Board outline (centred on the PCB table like the SimLab renderer)."""
        table = self._table()
        if table is None:
            return None
        x0 = table.x_mm + (table.footprint_x_mm - table.board_width_mm) / 2.0
        y0 = table.y_mm + (table.footprint_y_mm - table.board_height_mm) / 2.0
        return x0, y0, x0 + table.board_width_mm, y0 + table.board_height_mm

    def fiducials(self) -> list[tuple[float, float]]:
        """Fiducials in machine coordinates."""
        table = self._table()
        board = self.pcb_rect()
        if table is None or board is None:
            return []
        return [(board[0] + f.x_mm, board[1] + f.y_mm) for f in table.fiducials]

    def placements(self) -> list[tuple[float, float, float, str]]:
        result = []
        for row, step in enumerate(self.job_page.steps()):
            state = self._states[row] if row < len(self._states) else "pending"
            result.append(
                (float(step["target_x"]), float(step["target_y"]),
                 float(step.get("rotation", 0.0)), state)
            )
        return result

    # -- table ----------------------------------------------------------------------------
    def _schedule_reload(self) -> None:
        self._reload_timer.start()

    def reload_table(self) -> None:
        """Mirror the shared job table (one source of truth) with run states."""
        steps = self.job_page.steps()
        self._states = (self._states + ["pending"] * len(steps))[: len(steps)]
        current = self.table.currentRow()
        self.table.setRowCount(len(steps))
        for row, step in enumerate(steps):
            values = (
                f"P{row + 1}",
                str(step["part_code"]),
                str(step["package"]),
                str(step["feeder_id"]),
                f"{float(step['target_x']):.2f}",
                f"{float(step['target_y']):.2f}",
                f"{float(step.get('rotation', 0.0)):g}",
            )
            for column, value in enumerate(values):
                self.table.setItem(row, column, QTableWidgetItem(value))
            self._paint_state(row)
        if 0 <= current < len(steps):
            self.table.setCurrentCell(current, 0)
        self._update_counter()
        self.canvas.update()

    def _paint_state(self, row: int) -> None:
        state = self._states[row] if row < len(self._states) else "pending"
        label, key = part_state(state)
        item = QTableWidgetItem(label)
        item.setForeground(QColor(getattr(current_palette(), key)))
        self.table.setItem(row, len(TABLE_COLUMNS) - 1, item)

    def _update_counter(self) -> None:
        done = placed_count(self._states)
        self.table_header.setText(
            f"Danh sách tọa độ linh kiện (Placement/Centroid) — {done} / {len(self._states)} đã gắp"
        )

    def load_file(self, path: Path) -> int:
        """Load a KiCad .pos or a job CSV into the shared job table."""
        try:
            text = read_placement_text(path)
        except (OSError, ValueError) as exc:
            self.log("!", f"Không nạp được {path.name}: {exc}")
            return 0
        first = next((line for line in text.splitlines() if line.strip()), "")
        if path.suffix.lower() == ".pos" or first.startswith(("Ref,", '"Ref"', "#")):
            count = self.job_page.load_pos(path)
        else:
            count, _skipped = self.job_page.load_csv(path)
        self.reload_table()
        self.log("i", f"Nạp {count} linh kiện từ {path.name}")
        return count

    def load_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Nạp vị trí linh kiện", "", "Vị trí (*.csv *.pos);;Tất cả (*.*)"
        )
        if path:
            self.load_file(Path(path))

    def load_sample(self) -> None:
        """Add a small sample board (feeder chosen from the layout by package)."""
        feeders = self.job_page.feeder_for_packages()
        for part, _feeder, package, x, y, rot in SAMPLE_PCB:
            board = self.pcb_rect()
            ox, oy = (board[0], board[1]) if board else (0.0, 0.0)
            self.job_page.add_row(part, feeders.get(package, ""), package, ox + x, oy + y, rot)
        self.reload_table()
        self.log("i", f"Tải mẫu PCB: {len(SAMPLE_PCB)} linh kiện")

    def reset_states(self) -> None:
        self._states = ["pending"] * len(self._states)
        for row in range(self.table.rowCount()):
            self._paint_state(row)
        self._update_counter()
        self.canvas.update()

    # -- runner ---------------------------------------------------------------------------
    def set_checks(self, ok: bool, reason: str = "") -> None:
        """Lock the start buttons until the pre-run checklist passes."""
        self._checks_ok = ok
        self._checks_reason = reason
        self._update_buttons()

    def start(self, step_mode: bool) -> None:
        self.runner.options = replace(self.runner.options, step_mode=step_mode, start_row=0)
        self.job_page.start_job()

    def step(self) -> None:
        """First press starts in step mode; later presses place the next part."""
        if self.runner.running() and self.runner.is_paused():
            self.runner.resume()
        elif not self.runner.running():
            self.start(step_mode=True)

    def toggle_pause(self) -> None:
        if self.runner.is_paused():
            self.runner.resume()
        else:
            self.runner.pause()

    def _on_started(self, steps: object) -> None:
        rows = steps if isinstance(steps, list) else []
        self._running = True
        self._states = ["pending"] * max(len(rows), self.table.rowCount())
        self.reset_states()
        self.log("i", f"Bắt đầu job {len(rows)} linh kiện")
        self._update_buttons()

    def _on_step_state(self, row: int, state: str) -> None:
        count = self.table.rowCount()
        if count == 0:
            return
        index = row % count  # panel boards repeat the same table rows
        if index < len(self._states):
            self._states[index] = state
            self._paint_state(index)
        if state == "running":
            self.table.setCurrentCell(index, 0)
            self.canvas.carrying = self.table.item(index, 1).text() if self.table.item(index, 1) else ""
        elif state in ("done", "error", "skipped"):
            self.canvas.carrying = ""
        self._update_counter()
        self.canvas.update()

    def _on_finished(self, success: bool, message: str) -> None:
        self._running = False
        self.log("i" if success else "!", message)
        self._update_buttons()

    # -- machine state ---------------------------------------------------------------------
    def _on_state(self, state: str) -> None:
        self._state = state
        connected = state != "DISCONNECTED"
        self.badge.setText("● ĐÃ KẾT NỐI" if connected else "● NGẮT KẾT NỐI")
        self.badge.setObjectName("hmiBadgeOk" if connected and state not in ("ERROR", "ESTOP")
                                 else "hmiBadgeBad")
        self.badge.style().unpolish(self.badge)
        self.badge.style().polish(self.badge)
        if state in ("ERROR", "ESTOP"):
            self.badge.setText(f"● {state}")
        self.btn_connect.setText("Ngắt kết nối" if connected else "Kết nối")
        self.log("i", f"Trạng thái máy: {state}")
        self._update_buttons()

    def _update_buttons(self) -> None:
        state = self._state
        busy = self.runner.running()
        motion_ok = state in MOTION_STATES and not busy
        for key, button in self.jog_buttons.items():
            allowed = state in (MOTION_STATES if key == "HOME" else JOG_STATES)
            button.setEnabled(allowed and not busy)
        for button in (self.btn_vacuum, self.btn_blow):
            button.setEnabled(motion_ok)
        self.btn_led.setEnabled(motion_ok and self.led_output() != "")
        self.btn_connect.setEnabled(not busy and state in ("DISCONNECTED", *MOTION_STATES))
        can_start = not busy and self._checks_ok
        self.btn_auto.setEnabled(can_start)
        self.btn_step.setEnabled(can_start or (busy and self.runner.is_paused()))
        tip = "" if self._checks_ok else "Chưa sẵn sàng: " + self._checks_reason
        self.btn_auto.setToolTip(tip)
        self.btn_pause.setEnabled(busy)
        self.btn_pause.setText("Tiếp tục" if busy and self.runner.is_paused() else "Tạm dừng")
        self.btn_stop.setEnabled(busy)
        for button in (self.btn_load, self.btn_sample, self.btn_reset):
            button.setEnabled(not busy)

    def _on_position(self, position: dict[str, float]) -> None:
        cfg = self.cfg()
        nozzle = cfg.nozzles[0] if cfg.nozzles else None
        names = {"X": "X", "Y": "Y"}
        if nozzle is not None:
            names["Z"] = nozzle.z_axis
            names["C"] = nozzle.rotation_axis
        for label, axis in names.items():
            if axis in position:
                self.dro[label].setText(f"{position[axis]:.3f}")
        if "X" in position and "Y" in position:
            self.canvas.head = (position["X"], position["Y"])
            self.canvas.update()

    # -- manual control ---------------------------------------------------------------------
    def set_jog_step(self, value: float) -> None:
        self.jog_step = value
        for step, button in self.step_buttons.items():
            _set_flag(button, "active", step == value)

    def _axis_for(self, key: str) -> tuple[str, float]:
        cfg = self.cfg()
        nozzle = cfg.nozzles[0]
        sign = 1.0 if key.endswith("+") else -1.0
        axis = {"X": "X", "Y": "Y", "Z": nozzle.z_axis, "C": nozzle.rotation_axis}[key[0]]
        amount = JOG_ROTATION_DEG if key[0] == "C" else self.jog_step
        return axis, sign * amount

    def jog(self, key: str) -> None:
        axis, delta = self._axis_for(key)
        self.log("i", f"Jog {axis} {delta:+g}")
        self.controller.jog(axis, delta)

    def home(self) -> None:
        if self.confirm("Home", "Home máy? Các trục sẽ chuyển động về điểm gốc."):
            self.log("i", "Home")
            self.controller.home()

    def _real_machine(self) -> bool:
        return self.profile().driver == "gcode"

    def move_to_point(self, x: float, y: float) -> bool:
        """Move the head to a map point (confirmation on a real machine)."""
        if self._state not in JOG_STATES or self.runner.running():
            return False
        if self._real_machine() and not self.confirm(
            "Di chuyển", f"Đưa đầu máy tới X={x:.2f}, Y={y:.2f}?"
        ):
            return False
        self.log("i", f"Di chuyển tới ({x:.2f}, {y:.2f})")
        self.controller.move_to({"X": x, "Y": y})
        return True

    def move_to_row(self, row: int) -> bool:
        steps = self.job_page.steps()
        if not 0 <= row < len(steps):
            return False
        return self.move_to_point(float(steps[row]["target_x"]), float(steps[row]["target_y"]))

    def set_camera_mode(self, mode: str) -> None:
        self.camera_mode = mode
        self.map_header.setText(f"Bản đồ bàn máy: Feeder Bank & Vùng PCB — {mode}")
        _set_flag(self.btn_cam_down, "active", mode == "DOWN CAM")
        _set_flag(self.btn_cam_up, "active", mode == "UP CAM")

    def scan_fiducial(self) -> bool:
        """Visit the board fiducials; with a camera, measure each and fill the Job alignment table.

        Without a camera the head only moves to the first fiducial (measure by hand).
        """
        points = self.fiducials()
        if not points:
            self.log("!", "Bàn PCB chưa có fiducial")
            return False
        if self.camera_source is None:
            return self.move_to_point(*points[0])
        if self._state not in JOG_STATES or self.runner.running():
            return False
        if self._real_machine() and not self.confirm(
            "Quét fiducial", f"Đưa đầu máy qua {len(points)} fiducial và chụp camera trên?"
        ):
            return False
        source = self.camera_source
        rows = points[: self.job_page.fid_table.rowCount()]
        threading.Thread(target=self._scan_worker, args=(source, rows), daemon=True).start()
        return True

    def _scan_worker(self, source: CameraSource, points: list[tuple[float, float]]) -> None:
        offset = getattr(source, "mount_offset", lambda _c: (0.0, 0.0))("top")
        found = 0
        for row, (x, y) in enumerate(points):
            try:
                # The top camera, not the nozzle, must be over the fiducial.
                target = {"X": x - offset[0], "Y": y - offset[1]}
                self.controller.move_to(target).result(timeout=SCAN_MOVE_TIMEOUT_S)
                image = source.grab("top")
            except Exception as exc:  # noqa: BLE001 - report and stop the scan
                self.log_signal.emit("!", f"Quét fiducial dừng: {exc}")
                return
            blob = find_bright_blob(image, source.um_per_px("top"))
            if blob is None:
                self.log_signal.emit("!", f"Không thấy fiducial {row + 1} tại ({x:.2f}, {y:.2f})")
                continue
            measured = (x + blob.dx_mm, y + blob.dy_mm)
            self.fiducial_scanned.emit(row, x, y, measured[0], measured[1])
            found += 1
        self.log_signal.emit("i", f"Quét fiducial xong: {found}/{len(points)} điểm")

    def _on_fiducial_scanned(self, row: int, x: float, y: float, mx: float, my: float) -> None:
        self.job_page.set_fiducial(row, (x, y), (mx, my))
        self.log("i", f"Fiducial {row + 1}: thiết kế ({x:.3f}, {y:.3f}) → đo ({mx:.3f}, {my:.3f})")

    # -- live camera ------------------------------------------------------------------
    def set_camera_source(self, source: CameraSource | None) -> None:
        """Camera used for the live view and the fiducial scan (None disables them)."""
        self.stop_camera()
        if self.camera_source is not None and self.camera_source is not source:
            self.camera_source.close()
        self.camera_source = source
        has = source is not None
        self.btn_camera_live.setEnabled(has)
        self.btn_camera_live.setToolTip(
            f"Xem camera {source.name} trực tiếp (~{CAMERA_FPS} hình/giây)" if source is not None
            else "Hồ sơ máy không có nguồn camera (SimLab hoặc camera USB)"
        )
        self.btn_scan_fid.setToolTip(
            "Đi qua các fiducial, chụp camera trên và điền bảng căn chỉnh ở trang Job"
            if has else "Không có camera: chỉ đưa đầu máy tới fiducial đầu tiên để đo tay"
        )

    def camera_id(self) -> str:
        return "bottom" if self.camera_mode == "UP CAM" else "top"

    def toggle_camera(self, on: bool) -> None:
        if on:
            self.start_camera()
        else:
            self.stop_camera()

    def start_camera(self) -> bool:
        """Grab frames in a background thread and show them instead of the map."""
        if self.camera_source is None:
            return False
        self.stop_camera()
        self._camera_stop = threading.Event()
        self._camera_thread = threading.Thread(
            target=self._camera_loop, args=(self.camera_source, self._camera_stop), daemon=True
        )
        self._camera_thread.start()
        self.map_stack.setCurrentWidget(self.camera_label)
        self._set_live_checked(True)
        return True

    def _set_live_checked(self, on: bool) -> None:
        self.btn_camera_live.blockSignals(True)
        self.btn_camera_live.setChecked(on)
        self.btn_camera_live.blockSignals(False)

    def stop_camera(self) -> None:
        # Never wait on the UI thread: the grabber sees the event and ends by itself.
        self._camera_stop.set()
        self._camera_thread = None
        self.map_stack.setCurrentWidget(self.canvas)
        self._set_live_checked(False)

    def _camera_loop(self, source: CameraSource, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                frame = source.grab(self.camera_id())
            except Exception as exc:  # noqa: BLE001 - show and keep trying slowly
                self.camera_error.emit(str(exc))
                stop.wait(1.0)
                continue
            height, width = frame.shape[:2]
            rgb = np.ascontiguousarray(frame[:, :, 2::-1])
            image = QImage(rgb.data, width, height, 3 * width, QImage.Format.Format_RGB888).copy()
            if stop.is_set():
                return
            self.camera_frame.emit(image)
            stop.wait(1.0 / CAMERA_FPS)

    def _show_frame(self, image: QImage) -> None:
        if self._camera_thread is None:
            return  # a frame still in flight after the camera was switched off
        self.last_frame = image
        pixmap = QPixmap.fromImage(image).scaled(
            self.camera_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self.camera_label.setPixmap(pixmap)

    def vacuum_output(self) -> str:
        cfg = self.cfg()
        return cfg.nozzles[0].vacuum_actuator if cfg.nozzles else ""

    def blow_output(self) -> str:
        cfg = self.cfg()
        return cfg.nozzles[0].blow_actuator if cfg.nozzles else ""

    def led_output(self) -> str:
        actuators = self.cfg().actuators
        return next((name for name in ("led", "light", "camera_led") if name in actuators), "")

    def _set_output(self, name: str, on: bool) -> None:
        if not name:
            return
        self._outputs[name] = on
        self.log("i", f"{name} {'ON' if on else 'OFF'}")
        self.controller.set_actuator(name, on)

    def toggle_vacuum(self) -> None:
        name = self.vacuum_output()
        on = not self._outputs.get(name, False)
        if "pump" in self.cfg().actuators and on:
            self._set_output("pump", True)
        self._set_output(name, on)
        self.canvas.vacuum_on = on
        self.btn_vacuum.setText(f"Bơm hút: {'ON' if on else 'OFF'}")
        _set_flag(self.btn_vacuum, "on", on)
        self.canvas.update()

    def blow(self) -> None:
        """Short blow pulse; its length comes from the machine profile."""
        name = self.blow_output()
        if not name:
            return
        self._set_output(name, True)
        QTimer.singleShot(self.profile().blow_pulse_ms, lambda: self._set_output(name, False))

    def toggle_led(self) -> None:
        name = self.led_output()
        if not name:
            return
        on = not self._outputs.get(name, False)
        self._set_output(name, on)
        self.btn_led.setText(f"Đèn LED camera: {'ON' if on else 'OFF'}")
        _set_flag(self.btn_led, "on", on)
