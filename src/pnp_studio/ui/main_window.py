"""Main window: sidebar navigation, status bar and the E-STOP button."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from pnp_studio.config.schema import MachineConfig
from pnp_studio.core.errors import ERROR_CATALOG, ErrorCode
from pnp_studio.core.events import EventBus
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.ui.machine_page import MachinePage
from pnp_studio.ui.qt_bridge import QtEventBridge

SIDEBAR_ITEMS: list[tuple[str, str]] = [
    ("Bảng điều khiển", "Trang tổng quan: trạng thái máy, tiến độ job và cảnh báo."),
    ("Máy", "Kết nối, home, jog và điều khiển van, cảm biến."),
    ("Hiệu chuẩn", "Hiệu chuẩn camera, nozzle offset và hệ tọa độ."),
    ("Thư viện", "Thư viện linh kiện, footprint và package."),
    ("Feeder", "Cấu hình feeder, vị trí và kiểm tra băng linh kiện."),
    ("Job", "Tạo và quản lý job gắp-đặt từ file CAD/BOM."),
    ("Chạy", "Chạy, tạm dừng và theo dõi job."),
    ("Bảo trì", "Lịch bảo trì, kiểm tra và nhật ký máy."),
    ("Báo cáo", "Báo cáo năng suất và lỗi."),
    ("Trợ giúp", "Hướng dẫn sử dụng và thông tin phiên bản."),
]

STATE_LABELS = {
    "DISCONNECTED": "Chưa kết nối",
    "CONNECTED": "Đã kết nối",
    "HOMING": "Đang home",
    "IDLE": "Sẵn sàng",
    "RUNNING": "Đang chạy",
    "PAUSED": "Tạm dừng",
    "ERROR": "Lỗi",
    "ESTOP": "Dừng khẩn cấp",
}

STATE_COLORS = {
    "DISCONNECTED": "#888888",
    "CONNECTED": "#1e88e5",
    "HOMING": "#fb8c00",
    "IDLE": "#43a047",
    "RUNNING": "#43a047",
    "PAUSED": "#fb8c00",
    "ERROR": "#e53935",
    "ESTOP": "#b71c1c",
}

_CONNECTED_STATES = frozenset({"CONNECTED", "HOMING", "IDLE", "RUNNING", "PAUSED"})


class MainWindow(QMainWindow):
    """Application shell with sidebar navigation and machine status."""

    def __init__(self, controller: MachineController, bus: EventBus, cfg: MachineConfig) -> None:
        super().__init__()
        self._controller = controller
        self._cfg = cfg
        self._bridge = QtEventBridge(bus, self)
        self.setWindowTitle(self.tr("MS PnP Studio"))
        self.resize(1100, 700)
        self._build_ui()
        self._bridge.state_changed.connect(self._on_state_changed)
        self._bridge.position_changed.connect(self._on_position_changed)
        self._bridge.error_raised.connect(self._on_error)

    def _build_ui(self) -> None:
        central = QWidget(self)
        layout = QHBoxLayout(central)
        self.sidebar = QListWidget(central)
        for title, _ in SIDEBAR_ITEMS:
            self.sidebar.addItem(title)
        self.pages = QStackedWidget(central)
        self.machine_page = MachinePage(self._controller, self._cfg, self._bridge, self.pages)
        for title, description in SIDEBAR_ITEMS:
            if title == "Máy":
                self.pages.addWidget(self.machine_page)
            else:
                self.pages.addWidget(self._coming_soon(title, description))
        self.sidebar.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.sidebar.setCurrentRow(1)
        layout.addWidget(self.sidebar, 1)
        layout.addWidget(self.pages, 5)
        self.setCentralWidget(central)
        self._build_status_bar()
        self._build_estop()

    def _coming_soon(self, title: str, description: str) -> QWidget:
        page = QWidget(self.pages)
        layout = QVBoxLayout(page)
        heading = QLabel(self.tr("Sắp có"), page)
        heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        heading.setStyleSheet("font-size: 22px; font-weight: bold;")
        text = QLabel(f"{title}: {description}", page)
        text.setWordWrap(True)
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        layout.addWidget(heading)
        layout.addWidget(text)
        layout.addStretch(1)
        return page

    def _build_status_bar(self) -> None:
        bar = self.statusBar()
        self.connection_label = QLabel(self.tr("Chưa kết nối"), bar)
        self.state_label = QLabel(self.tr("Chưa kết nối"), bar)
        self.position_labels: dict[str, QLabel] = {}
        bar.addWidget(self.connection_label)
        bar.addWidget(self.state_label)
        for axis in self._cfg.axes:
            label = QLabel(f"{axis.name}: 0.000", bar)
            self.position_labels[axis.name] = label
            bar.addWidget(label)

    def _build_estop(self) -> None:
        self.estop_button = QPushButton(self.tr("E-STOP"), self)
        self.estop_button.setStyleSheet(
            "background-color: #c62828; color: white; font-weight: bold; padding: 8px 18px;"
        )
        self.estop_button.clicked.connect(self._on_estop)
        toolbar = self.addToolBar(self.tr("An toàn"))
        toolbar.setMovable(False)
        toolbar.addWidget(self.estop_button)

    def _on_estop(self) -> None:
        self._controller.estop()

    def _on_state_changed(self, state: str) -> None:
        label = STATE_LABELS.get(state, state)
        self.state_label.setText(f"{label} ({state})")
        color = STATE_COLORS.get(state, "#888888")
        self.state_label.setStyleSheet(f"color: {color}; font-weight: bold;")
        if state in _CONNECTED_STATES:
            self.connection_label.setText(self.tr("Đã kết nối"))
        elif state == "DISCONNECTED":
            self.connection_label.setText(self.tr("Chưa kết nối"))

    def _on_position_changed(self, position: dict[str, float]) -> None:
        for name, label in self.position_labels.items():
            if name in position:
                label.setText(f"{name}: {position[name]:.3f}")

    def _on_error(self, code: str, detail: str) -> None:
        try:
            info = ERROR_CATALOG[ErrorCode(code)]
        except (KeyError, ValueError):
            QMessageBox.warning(self, self.tr("Lỗi"), f"{code}: {detail}")
            return
        QMessageBox.critical(
            self,
            info.title_vi,
            f"{info.title_vi}\n\n{self.tr('Nguyên nhân')}: {info.cause_vi}\n"
            f"{self.tr('Cách khắc phục')}: {info.fix_vi}\n\n{detail}",
        )

    def closeEvent(self, event: QCloseEvent) -> None:
        self._bridge.close()
        super().closeEvent(event)
