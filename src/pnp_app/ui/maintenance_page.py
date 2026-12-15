"""Maintenance page: counters and a maintenance log stored in the user data directory."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

import yaml
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pnp_app.maintenance_schedule import TaskStatus, load_schedule, schedule_status
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.core.paths import atomic_write_text, user_data_dir

COLUMNS = ("Thời điểm", "Hành động", "Ghi chú")


def maintenance_path() -> Path:
    """Where the maintenance log is stored."""
    return user_data_dir() / "maintenance.yaml"


def maintenance_reports_dir() -> Path:
    """Where maintenance CSV exports are written."""
    path = user_data_dir() / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


class MaintenancePage(QWidget):
    """Counters from the simulation plus a persistent maintenance log."""

    def __init__(self, context: SimContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self._build_ui()
        self.load()
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._update_counters)
        self._timer.start()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.counters = QLabel("", self)
        self.counters.setStyleSheet("font-size: 14px;")
        layout.addWidget(self.counters)
        self.schedule_label = QLabel("", self)
        self.schedule_label.setWordWrap(True)
        layout.addWidget(self.schedule_label)
        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)
        entry = QHBoxLayout()
        self.action_edit = QLineEdit(self)
        self.action_edit.setPlaceholderText("Hành động (ví dụ: tra dầu ray X)")
        self.note_edit = QLineEdit(self)
        self.note_edit.setPlaceholderText("Ghi chú")
        self.btn_add = QPushButton("Thêm", self)
        self.btn_add.clicked.connect(self.add_entry)
        self.btn_save = QPushButton("Lưu", self)
        self.btn_save.clicked.connect(self.save)
        self.btn_export = QPushButton("Xuất CSV", self)
        self.btn_export.clicked.connect(self.export_csv)
        entry.addWidget(self.action_edit, 2)
        entry.addWidget(self.note_edit, 2)
        entry.addWidget(self.btn_add)
        entry.addWidget(self.btn_save)
        entry.addWidget(self.btn_export)
        layout.addLayout(entry)

    def schedule(self, warn_ratio: float, now: datetime | None = None) -> list[TaskStatus]:
        """Status of every scheduled task against the log; also shown on the page."""
        statuses = schedule_status(
            load_schedule(), self.entries(), now or datetime.now(), warn_ratio
        )
        marks = {"ok": "✔", "soon": "⚠", "due": "✖"}
        self.schedule_label.setText(
            "Lịch bảo trì: " + " · ".join(f"{marks[s.level]} {s.text()}" for s in statuses)
        )
        return statuses

    def _update_counters(self) -> None:
        if not self.context.loaded:
            self.counters.setText("Mô phỏng chưa chạy")
            return
        world = self.context.world
        errors = sum(1 for event in world.events.events if event.category == "error")
        self.counters.setText(
            f"Thời gian mô phỏng: {world.clock.sim_time:.1f}s · "
            f"Linh kiện đã đặt: {len(world.placements)} · Lỗi: {errors}"
        )

    def add_entry(self, action: str | None = None, note: str = "") -> None:
        """Append one maintenance entry."""
        action = action if action is not None else self.action_edit.text().strip()
        if not action:
            return
        row = self.table.rowCount()
        self.table.insertRow(row)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        for column, value in enumerate((stamp, action, note or self.note_edit.text().strip())):
            self.table.setItem(row, column, QTableWidgetItem(value))
        self.action_edit.clear()
        self.note_edit.clear()

    def entries(self) -> list[tuple[str, str, str]]:
        """Read the table into (time, action, note) tuples."""
        result: list[tuple[str, str, str]] = []
        for row in range(self.table.rowCount()):
            values = []
            for column in range(len(COLUMNS)):
                item = self.table.item(row, column)
                values.append(item.text() if item is not None else "")
            result.append((values[0], values[1], values[2]))
        return result

    def save(self) -> None:
        """Write the log to the user data directory."""
        data = {
            "entries": [
                {"time": stamp, "action": action, "note": note}
                for stamp, action, note in self.entries()
            ]
        }
        path = maintenance_path()
        atomic_write_text(path, yaml.safe_dump(data, allow_unicode=True, sort_keys=False))
        QMessageBox.information(self, "Bảo trì", f"Đã lưu {path}")

    def export_csv(self) -> Path:
        """Write the maintenance log to a timestamped CSV file and return its path."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = maintenance_reports_dir() / f"maintenance_{stamp}.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(COLUMNS)
            for entry in self.entries():
                writer.writerow(entry)
        QMessageBox.information(self, "Bảo trì", f"Đã xuất {path}")
        return path

    def load(self) -> None:
        """Load the log from the user data directory."""
        path = maintenance_path()
        if not path.is_file():
            return
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            return
        self.table.setRowCount(0)
        for item in data.get("entries", []):
            row = self.table.rowCount()
            self.table.insertRow(row)
            for column, key in enumerate(("time", "action", "note")):
                self.table.setItem(row, column, QTableWidgetItem(str(item.get(key, ""))))
