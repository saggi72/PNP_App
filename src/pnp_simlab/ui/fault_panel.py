"""Fault panel: switch faults on and off and schedule them."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pnp_simlab.engine.faults import FaultKind, FaultSpec, TriggerMode
from pnp_simlab.servers.line_server import SimContext

FAULT_LABELS: dict[FaultKind, str] = {
    FaultKind.DISCONNECT: "Mất kết nối",
    FaultKind.NO_OK: "Không trả ok (timeout)",
    FaultKind.M400_HANG: "M400 treo",
    FaultKind.LOST_STEP: "Mất bước trục",
    FaultKind.HOME_SWITCH: "Công tắc home hỏng",
    FaultKind.VACUUM_LEAK: "Rò chân không",
    FaultKind.SENSOR_STUCK: "Cảm biến áp suất kẹt",
    FaultKind.FEEDER_JAM: "Feeder kẹt",
    FaultKind.FEEDER_EMPTY: "Feeder hết linh kiện",
    FaultKind.TAPE_DRIFT: "Túi băng trôi",
    FaultKind.WRONG_PART: "Sai linh kiện",
    FaultKind.PART_STANDING: "Linh kiện dựng đứng",
    FaultKind.PART_DROP: "Rơi linh kiện",
    FaultKind.CAMERA_LOST: "Camera mất tín hiệu",
    FaultKind.CAMERA_BLUR: "Camera mờ",
    FaultKind.CAMERA_BRIGHTNESS: "Camera đổi sáng",
    FaultKind.ESTOP: "Bấm E-STOP",
    FaultKind.DOOR_OPEN: "Mở cửa",
}

MODE_LABELS: dict[TriggerMode, str] = {
    TriggerMode.MANUAL: "Thủ công",
    TriggerMode.AT_TIME: "Tại thời điểm t",
    TriggerMode.AFTER_PICKS: "Sau N lần nhặt",
    TriggerMode.PROBABILITY: "Xác suất mỗi sự kiện",
}

TARGET_HINTS = {
    FaultKind.SENSOR_STUCK: "n1_pressure",
    FaultKind.FEEDER_JAM: "f1",
    FaultKind.FEEDER_EMPTY: "f1",
    FaultKind.TAPE_DRIFT: "f1",
    FaultKind.WRONG_PART: "f1",
    FaultKind.CAMERA_LOST: "top",
    FaultKind.CAMERA_BLUR: "top",
    FaultKind.CAMERA_BRIGHTNESS: "top",
}

COLUMN_NAME = 0
COLUMN_ACTIVE = 1
COLUMN_TARGET = 2
COLUMN_VALUE = 3


class FaultPanel(QWidget):
    """Table of every injectable fault with on/off switches and a scheduler."""

    def __init__(self, context: SimContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self._rows: dict[FaultKind, int] = {}
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        schedule = QHBoxLayout()
        schedule.addWidget(QLabel("Lịch:"))
        self.mode_combo = QComboBox()
        for mode, label in MODE_LABELS.items():
            self.mode_combo.addItem(label, mode)
        self.mode_combo.setToolTip("Cách lỗi được kích hoạt")
        schedule.addWidget(self.mode_combo)
        self.param_spin = QDoubleSpinBox()
        self.param_spin.setRange(0.0, 1_000_000.0)
        self.param_spin.setDecimals(3)
        self.param_spin.setToolTip("Thời điểm (giây), số lần nhặt hoặc xác suất 0..1")
        schedule.addWidget(self.param_spin)
        self.schedule_button = QPushButton("Thêm lịch cho lỗi đang chọn")
        self.schedule_button.setToolTip("Áp lịch kích hoạt cho dòng lỗi đang chọn")
        schedule.addWidget(self.schedule_button)
        schedule.addStretch(1)
        layout.addLayout(schedule)
        self.table = QTableWidget(len(FAULT_LABELS), 4, self)
        self.table.setHorizontalHeaderLabels(["Lỗi", "Bật", "Đối tượng", "Giá trị"])
        self.table.verticalHeader().setVisible(False)
        self.table.setColumnWidth(COLUMN_NAME, 220)
        self.table.setColumnWidth(COLUMN_ACTIVE, 50)
        self.table.setColumnWidth(COLUMN_TARGET, 140)
        for row, (kind, label) in enumerate(FAULT_LABELS.items()):
            self._rows[kind] = row
            name_item = QTableWidgetItem(label)
            name_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            name_item.setData(Qt.ItemDataRole.UserRole, kind)
            self.table.setItem(row, COLUMN_NAME, name_item)
            active_item = QTableWidgetItem()
            active_item.setFlags(
                Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable
            )
            active_item.setCheckState(Qt.CheckState.Unchecked)
            self.table.setItem(row, COLUMN_ACTIVE, active_item)
            target_item = QTableWidgetItem(TARGET_HINTS.get(kind, ""))
            self.table.setItem(row, COLUMN_TARGET, target_item)
            value_item = QTableWidgetItem("0")
            self.table.setItem(row, COLUMN_VALUE, value_item)
        self.table.itemChanged.connect(self._on_item_changed)
        self.schedule_button.clicked.connect(self._on_schedule)
        layout.addWidget(self.table)

    def _kind_at(self, row: int) -> FaultKind | None:
        item = self.table.item(row, COLUMN_NAME)
        if item is None:
            return None
        kind = item.data(Qt.ItemDataRole.UserRole)
        return kind if isinstance(kind, FaultKind) else None

    def _target_at(self, row: int) -> str:
        item = self.table.item(row, COLUMN_TARGET)
        return item.text().strip() if item is not None else ""

    def _value_at(self, row: int) -> float:
        item = self.table.item(row, COLUMN_VALUE)
        if item is None:
            return 0.0
        try:
            return float(item.text())
        except ValueError:
            return 0.0

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() != COLUMN_ACTIVE:
            return
        kind = self._kind_at(item.row())
        if kind is None:
            return
        faults = self.context.faults
        if item.checkState() == Qt.CheckState.Checked:
            faults.trigger(kind, target=self._target_at(item.row()), value=self._value_at(item.row()))
        else:
            faults.clear(kind)

    def _on_schedule(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        kind = self._kind_at(row)
        if kind is None:
            return
        mode = self.mode_combo.currentData()
        if not isinstance(mode, TriggerMode):
            return
        param = self.param_spin.value()
        spec = FaultSpec(kind=kind, mode=mode, target=self._target_at(row))
        if mode is TriggerMode.AT_TIME:
            spec.at_time_s = param
        elif mode is TriggerMode.AFTER_PICKS:
            spec.after_picks = int(param)
        elif mode is TriggerMode.PROBABILITY:
            spec.probability = min(max(param, 0.0), 1.0)
        self.context.faults.add(spec)

    def refresh(self) -> None:
        """Sync the checkboxes with the fault manager (after a world rebuild)."""
        faults = self.context.faults
        self.table.blockSignals(True)
        for kind, row in self._rows.items():
            item = self.table.item(row, COLUMN_ACTIVE)
            if item is not None:
                state = (
                    Qt.CheckState.Checked
                    if faults.is_active(kind)
                    else Qt.CheckState.Unchecked
                )
                item.setCheckState(state)
        self.table.blockSignals(False)

    def set_active(self, kind: FaultKind, active: bool) -> None:
        """Check or uncheck one fault row (used by tests and shortcuts)."""
        row = self._rows[kind]
        item = self.table.item(row, COLUMN_ACTIVE)
        if item is not None:
            item.setCheckState(
                Qt.CheckState.Checked if active else Qt.CheckState.Unchecked
            )
