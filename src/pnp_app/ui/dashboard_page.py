"""Dashboard page: a friendly welcome screen with status and quick actions."""
from __future__ import annotations

from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pnp_app.ui.labels import STATE_COLORS, STATE_LABELS
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.config.schema import MachineConfig
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.ui.qt_bridge import QtEventBridge

MAX_EVENTS = 100
SECONDS_PER_HOUR = 3600.0

WELCOME_TITLE = "Chào mừng đến MS PnP Studio"
WELCOME_HINT = (
    "Bắt đầu: bấm Kết nối → Home → jog từng trục. "
    "Mở SimLab để xem máy chuyển động trong tab 3D."
)


class DashboardPage(QWidget):
    """Overview of the machine: state, position, sim time and recent events."""

    open_simlab = pyqtSignal()
    open_error_history = pyqtSignal()
    open_maintenance = pyqtSignal()

    def __init__(
        self,
        controller: MachineController,
        bridge: QtEventBridge,
        context: SimContext,
        cfg: MachineConfig,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.context = context
        self.cfg = cfg
        self._build_ui()
        bridge.state_changed.connect(self._on_state)
        bridge.position_changed.connect(self._on_position)
        bridge.error_raised.connect(self._on_error)
        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._update_sim)
        self._timer.start()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        title = QLabel(WELCOME_TITLE, self)
        title.setStyleSheet("font-size: 22px; font-weight: bold;")
        hint = QLabel(WELCOME_HINT, self)
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        layout.addWidget(title)
        layout.addWidget(hint)

        self.maintenance_button = QPushButton("", self)
        self.maintenance_button.setObjectName("maintenanceReminder")
        self.maintenance_button.setStyleSheet(
            "#maintenanceReminder { background: #b45309; color: white; font-weight: bold;"
            " text-align: left; padding: 8px 14px; border: none; border-radius: 6px; }"
        )
        self.maintenance_button.clicked.connect(self.open_maintenance.emit)
        self.maintenance_button.hide()
        layout.addWidget(self.maintenance_button)

        state_box = QGroupBox("Trạng thái máy", self)
        state_layout = QGridLayout(state_box)
        self.state_label = QLabel("Chưa kết nối", state_box)
        self._style_state("DISCONNECTED")
        self.sim_label = QLabel("t=0.00s · 1×", state_box)
        self.cph_label = QLabel("--", state_box)
        self.error_rate_label = QLabel("--", state_box)
        state_layout.addWidget(QLabel("Trạng thái:", state_box), 0, 0)
        state_layout.addWidget(self.state_label, 0, 1)
        state_layout.addWidget(QLabel("Mô phỏng:", state_box), 1, 0)
        state_layout.addWidget(self.sim_label, 1, 1)
        state_layout.addWidget(QLabel("Năng suất:", state_box), 2, 0)
        state_layout.addWidget(self.cph_label, 2, 1)
        state_layout.addWidget(QLabel("Tỉ lệ lỗi:", state_box), 3, 0)
        state_layout.addWidget(self.error_rate_label, 3, 1)
        layout.addWidget(state_box)

        position_box = QGroupBox("Vị trí trục (mm)", self)
        position_layout = QGridLayout(position_box)
        self.position_labels: dict[str, QLabel] = {}
        for index, axis in enumerate(self.cfg.axes):
            label = QLabel("0.000", position_box)
            label.setStyleSheet("font-family: Consolas, monospace; font-size: 16px;")
            position_layout.addWidget(
                QLabel(f"{axis.name}:", position_box), index // 3, (index % 3) * 2
            )
            position_layout.addWidget(label, index // 3, (index % 3) * 2 + 1)
            self.position_labels[axis.name] = label
        layout.addWidget(position_box)

        buttons = QHBoxLayout()
        self.btn_connect = QPushButton("Kết nối", self)
        self.btn_connect.setObjectName("primary")
        self.btn_connect.clicked.connect(self.controller.connect)
        self.btn_home = QPushButton("Home", self)
        self.btn_home.clicked.connect(self.controller.home)
        self.btn_simlab = QPushButton("Mở SimLab", self)
        self.btn_simlab.clicked.connect(self.open_simlab.emit)
        self.btn_estop = QPushButton("E-STOP", self)
        self.btn_estop.setObjectName("danger")
        self.btn_estop.clicked.connect(self.controller.estop)
        buttons.addWidget(self.btn_connect)
        buttons.addWidget(self.btn_home)
        buttons.addWidget(self.btn_simlab)
        self.btn_errors = QPushButton("Lịch sử lỗi", self)
        self.btn_errors.setToolTip("Xem các lỗi gần đây và hướng dẫn khắc phục")
        self.btn_errors.clicked.connect(self.open_error_history.emit)
        buttons.addWidget(self.btn_errors)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_estop)
        layout.addLayout(buttons)

        events_box = QGroupBox("Sự kiện gần đây", self)
        events_layout = QVBoxLayout(events_box)
        self.events = QListWidget(events_box)
        events_layout.addWidget(self.events)
        layout.addWidget(events_box, 1)

    def set_maintenance_reminder(self, text: str) -> None:
        """Show the maintenance warning, or hide it when ``text`` is empty."""
        self.maintenance_button.setText(f"⚠ {text}" if text else "")
        self.maintenance_button.setVisible(bool(text))

    def _add_event(self, text: str) -> None:
        self.events.addItem(text)
        while self.events.count() > MAX_EVENTS:
            self.events.takeItem(0)
        self.events.scrollToBottom()

    def _on_state(self, state: str) -> None:
        label = STATE_LABELS.get(state, state)
        self.state_label.setText(f"{label} ({state})")
        self._style_state(state)
        self._add_event(f"Trạng thái: {label}")

    def _style_state(self, state: str) -> None:
        """State as a coloured chip with white text (readable on both themes)."""
        self.state_label.setStyleSheet(
            f"font-size: 20px; font-weight: bold; color: white; border-radius: 6px;"
            f" padding: 4px 12px; background: {STATE_COLORS.get(state, '#6b7280')};"
        )

    def _on_position(self, position: dict[str, float]) -> None:
        for name, label in self.position_labels.items():
            if name in position:
                label.setText(f"{position[name]:.3f}")

    def _on_error(self, code: str, detail: str) -> None:
        self._add_event(f"Lỗi {code}: {detail}")

    def cph(self) -> float:
        """Components per hour from the placements and the simulation time."""
        if not self.context.loaded:
            return 0.0
        world = self.context.world
        elapsed = world.clock.sim_time
        if elapsed <= 0.0:
            return 0.0
        return len(world.placements) / (elapsed / SECONDS_PER_HOUR)

    def error_rate(self) -> float:
        """Share of error events among all simulation events (0..1)."""
        if not self.context.loaded:
            return 0.0
        events = self.context.world.events.events
        if not events:
            return 0.0
        errors = sum(1 for event in events if event.category == "error")
        return errors / len(events)

    def _update_sim(self) -> None:
        if not self.context.loaded:
            self.sim_label.setText("t=0.00s · 1×")
            self.cph_label.setText("--")
            self.error_rate_label.setText("--")
            return
        world = self.context.world
        self.sim_label.setText(f"t={world.clock.sim_time:.2f}s · {world.clock.speed:g}×")
        self.cph_label.setText(f"{self.cph():.0f} linh kiện/giờ")
        self.error_rate_label.setText(f"{self.error_rate() * 100.0:.1f} %")
