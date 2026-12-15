"""Machine page: connection, homing, jogging, actuators, sensors and simulation."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pnp_studio.config.schema import MachineConfig
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.ui.qt_bridge import QtEventBridge

STEPS_MM = (0.01, 0.1, 1.0, 10.0)
SPEEDUPS = (1.0, 10.0, 100.0, 1000.0)

_CONNECTED_STATES = frozenset({"CONNECTED", "HOMING", "IDLE", "RUNNING", "PAUSED"})


class MachinePage(QWidget):
    """Controls for connecting, homing, jogging, I/O and fault injection."""

    sensor_updated = pyqtSignal(str, float)

    def __init__(
        self,
        controller: MachineController,
        cfg: MachineConfig,
        bridge: QtEventBridge,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._controller = controller
        self._cfg = cfg
        self._bridge = bridge
        self._state = "DISCONNECTED"
        # Hosts may set a callback that vetoes Home (e.g. a confirmation dialog).
        self.confirm_home: Callable[[], bool] | None = None
        self._build_ui()
        bridge.state_changed.connect(self._on_state)
        bridge.position_changed.connect(self._on_position)
        bridge.io_changed.connect(self._log_io)
        bridge.error_raised.connect(self._log_error)
        self.sensor_updated.connect(self._on_sensor)
        self._sensor_timer = QTimer(self)
        self._sensor_timer.setInterval(200)
        self._sensor_timer.timeout.connect(self._poll_sensors)
        self._sensor_timer.start()
        self._on_state("DISCONNECTED")

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.addWidget(self._build_connection_group())
        layout.addWidget(self._build_motion_group())
        layout.addWidget(self._build_io_group())
        sim_group = self._build_sim_group()
        if sim_group is not None:
            layout.addWidget(sim_group)
        layout.addWidget(self._build_log_group())
        layout.addStretch(1)

    def _build_connection_group(self) -> QGroupBox:
        group = QGroupBox(self.tr("Kết nối"), self)
        row = QHBoxLayout(group)
        self.driver_combo = QComboBox(group)
        self.driver_combo.addItems(["sim", "gcode"])
        self.driver_combo.setCurrentText(self._cfg.motion.driver)
        self.port_combo = QComboBox(group)
        self.port_combo.setEditable(True)
        self.port_combo.addItems([f"COM{i}" for i in range(1, 9)])
        self.port_combo.setCurrentText(self._cfg.motion.port or "COM3")
        self.connect_button = QPushButton(self.tr("Kết nối"), group)
        self.connect_button.clicked.connect(self._on_connect)
        self.disconnect_button = QPushButton(self.tr("Ngắt"), group)
        self.disconnect_button.clicked.connect(self._on_disconnect)
        row.addWidget(QLabel(self.tr("Driver"), group))
        row.addWidget(self.driver_combo)
        row.addWidget(QLabel(self.tr("Cổng"), group))
        row.addWidget(self.port_combo)
        row.addWidget(self.connect_button)
        row.addWidget(self.disconnect_button)
        return group

    def _build_motion_group(self) -> QGroupBox:
        group = QGroupBox(self.tr("Chuyển động"), self)
        layout = QVBoxLayout(group)
        top = QHBoxLayout()
        self.home_button = QPushButton(self.tr("Home"), group)
        self.home_button.clicked.connect(self._on_home)
        self.reset_button = QPushButton(self.tr("Reset"), group)
        self.reset_button.clicked.connect(self._on_reset)
        self.step_combo = QComboBox(group)
        for step in STEPS_MM:
            self.step_combo.addItem(f"{step:g} mm", step)
        self.step_combo.setCurrentIndex(2)
        top.addWidget(self.home_button)
        top.addWidget(self.reset_button)
        top.addWidget(QLabel(self.tr("Bước"), group))
        top.addWidget(self.step_combo)
        top.addStretch(1)
        layout.addLayout(top)
        grid = QGridLayout()
        self.jog_buttons: dict[tuple[str, int], QPushButton] = {}
        self.position_labels: dict[str, QLabel] = {}
        for row, axis in enumerate(self._cfg.axes):
            label = QLabel(f"{axis.name}: 0.000", group)
            self.position_labels[axis.name] = label
            minus = QPushButton(f"{axis.name} −", group)
            plus = QPushButton(f"{axis.name} +", group)
            minus.clicked.connect(lambda _=False, name=axis.name: self._on_jog(name, -1))
            plus.clicked.connect(lambda _=False, name=axis.name: self._on_jog(name, 1))
            self.jog_buttons[(axis.name, -1)] = minus
            self.jog_buttons[(axis.name, 1)] = plus
            grid.addWidget(label, row, 0)
            grid.addWidget(minus, row, 1)
            grid.addWidget(plus, row, 2)
        layout.addLayout(grid)
        return group

    def _build_io_group(self) -> QGroupBox:
        group = QGroupBox(self.tr("Van và cảm biến"), self)
        layout = QGridLayout(group)
        self.actuator_buttons: dict[str, QPushButton] = {}
        names = ["pump"]
        for nozzle in self._cfg.nozzles:
            names.extend([nozzle.vacuum_actuator, nozzle.blow_actuator])
        for index, name in enumerate(names):
            button = QPushButton(name, group)
            button.setCheckable(True)
            button.toggled.connect(
                lambda checked, actuator=name: self._on_actuator(actuator, checked)
            )
            self.actuator_buttons[name] = button
            layout.addWidget(button, index // 4, index % 4)
        self.pressure_labels: dict[str, QLabel] = {}
        for index, sensor in enumerate(self._cfg.sensors):
            label = QLabel(f"{sensor}: --", group)
            self.pressure_labels[sensor] = label
            layout.addWidget(label, 2, index)
        return group

    def _build_sim_group(self) -> QGroupBox | None:
        sim = self._controller.simulation
        if sim is None:
            return None
        group = QGroupBox(self.tr("Giả lập"), self)
        layout = QGridLayout(group)
        self.sim_buttons: dict[str, QPushButton] = {}
        actions = [
            (self.tr("Mất kết nối"), sim.inject_disconnect, "mất kết nối (lệnh sau báo E102)"),
            (self.tr("Timeout lệnh"), sim.inject_timeout, "timeout lệnh (lệnh sau báo E103)"),
            (self.tr("Home thất bại"), sim.inject_home_failure, "home thất bại (lần sau báo E203)"),
            (self.tr("Hút không đạt"), sim.inject_vacuum_failure, "hút không đạt (báo E301)"),
        ]
        for index, (label, handler, note) in enumerate(actions):
            button = QPushButton(label, group)
            button.clicked.connect(self._sim_slot(handler, note))
            self.sim_buttons[label] = button
            layout.addWidget(button, index // 2, index % 2)
        self.speed_combo = QComboBox(group)
        for value in SPEEDUPS:
            self.speed_combo.addItem(f"{value:g}×", value)
        try:
            index = SPEEDUPS.index(self._cfg.sim.speedup)
        except ValueError:
            index = 0
        self.speed_combo.setCurrentIndex(index)
        self.speed_combo.currentIndexChanged.connect(self._on_speed_changed)
        layout.addWidget(QLabel(self.tr("Tốc độ mô phỏng"), group), 2, 0)
        layout.addWidget(self.speed_combo, 2, 1)
        return group

    def _build_log_group(self) -> QGroupBox:
        group = QGroupBox(self.tr("Nhật ký"), self)
        layout = QVBoxLayout(group)
        self.log_view = QPlainTextEdit(group)
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(200)
        self.log_view.setFixedHeight(110)
        layout.addWidget(self.log_view)
        return group

    def _sim_slot(self, handler: Callable[[], None], note: str) -> Callable[[bool], None]:
        def slot(_checked: bool = False) -> None:
            handler()
            self._append_log(f"Giả lập: {note}")

        return slot

    def _append_log(self, text: str) -> None:
        self.log_view.appendPlainText(text)

    def _log_io(self, payload: dict[str, Any]) -> None:
        event = payload.get("event")
        if event == "reconnect_scheduled":
            self._append_log(
                f"Mất kết nối — thử lại sau {payload.get('delay_s', 5.0):g} giây..."
            )
            return
        if event == "reconnect_failed":
            self._append_log(f"Kết nối lại thất bại: {payload.get('detail', '')}")
            return
        if event == "reconnected":
            self._append_log("Đã kết nối lại thành công")
            return
        name = payload.get("name", "?")
        state = "BẬT" if payload.get("on") else "TẮT"
        self._append_log(f"IO: {name} {state}")

    def _log_error(self, code: str, detail: str) -> None:
        self._append_log(f"Lỗi {code}: {detail}")

    def _on_connect(self) -> None:
        self._controller.connect()

    def _on_disconnect(self) -> None:
        self._controller.disconnect()

    def _on_home(self) -> None:
        if self.confirm_home is not None and not self.confirm_home():
            return
        self._controller.home()

    def _on_reset(self) -> None:
        self._controller.reset()

    def _on_jog(self, axis: str, sign: int) -> None:
        step = float(self.step_combo.currentData())
        self._controller.jog(axis, sign * step)

    def _on_actuator(self, name: str, on: bool) -> None:
        self._controller.set_actuator(name, on)

    def _on_speed_changed(self) -> None:
        sim = self._controller.simulation
        if sim is not None:
            sim.set_speedup(float(self.speed_combo.currentData()))

    def _poll_sensors(self) -> None:
        if self._controller.state not in _CONNECTED_STATES:
            return
        for name in self._cfg.sensors:
            future = self._controller.read_sensor(name)
            future.add_done_callback(lambda f, sensor=name: self._emit_sensor(sensor, f))

    def _emit_sensor(self, name: str, future: Any) -> None:
        try:
            value = future.result()
        except Exception:  # noqa: BLE001
            return
        self.sensor_updated.emit(name, value)

    def _on_sensor(self, name: str, value: float) -> None:
        if self._state not in _CONNECTED_STATES:
            return
        label = self.pressure_labels.get(name)
        if label is not None:
            label.setText(f"{name}: {value:.1f} kPa")

    def _on_state(self, state: str) -> None:
        self._state = state
        self._append_log(f"Trạng thái: {state}")
        connected = state in _CONNECTED_STATES
        self.connect_button.setEnabled(state == "DISCONNECTED")
        self.disconnect_button.setEnabled(state in ("CONNECTED", "IDLE"))
        self.home_button.setEnabled(state in ("CONNECTED", "IDLE"))
        self.reset_button.setEnabled(state in ("ERROR", "ESTOP"))
        for button in self.jog_buttons.values():
            button.setEnabled(state == "IDLE")
        for button in self.actuator_buttons.values():
            button.setEnabled(connected)
        if not connected:
            self._clear_outputs_display()

    def _clear_outputs_display(self) -> None:
        """Show actuators as off and pressure as unknown after a safety stop."""
        for button in self.actuator_buttons.values():
            button.blockSignals(True)
            button.setChecked(False)
            button.blockSignals(False)
        for name, label in self.pressure_labels.items():
            label.setText(f"{name}: --")

    def _on_position(self, position: dict[str, float]) -> None:
        for name, label in self.position_labels.items():
            if name in position:
                label.setText(f"{name}: {position[name]:.3f}")
