"""Reports page: production summary from the simulation and CSV export."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

import pyqtgraph as pg
from PyQt6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pnp_app.shift_log import HEADERS_VI, JobRecord, csv_cell, export_csv, load_records
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.core.paths import user_data_dir

COLUMNS = ("Linh kiện", "Đích X", "Đích Y", "Thực X", "Thực Y", "Sai số (mm)")
SECONDS_PER_HOUR = 3600.0
MAX_SHIFT_ROWS = 500  # newest jobs shown; the CSV export always holds every record


def reports_dir() -> Path:
    """Where report CSV files are written."""
    path = user_data_dir() / "reports"
    path.mkdir(parents=True, exist_ok=True)
    return path


class ReportsPage(QWidget):
    """Placement results of the simulation with a CSV export."""

    def __init__(self, context: SimContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.summary = QLabel("", self)
        self.summary.setStyleSheet("font-size: 14px;")
        layout.addWidget(self.summary)
        self.chart = pg.PlotWidget(title="CPH — linh kiện/giờ theo thời gian mô phỏng")
        self.chart.showGrid(x=True, y=True, alpha=0.3)
        self.chart.setLabel("bottom", "Thời gian mô phỏng (s)")
        self.chart.setLabel("left", "CPH")
        self.chart_curve = self.chart.plot(pen=pg.mkPen("#1565c0", width=2))
        layout.addWidget(self.chart, 1)
        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 2)
        buttons = QHBoxLayout()
        self.btn_refresh = QPushButton("Làm mới", self)
        self.btn_refresh.clicked.connect(self.refresh)
        self.btn_export = QPushButton("Xuất CSV", self)
        self.btn_export.clicked.connect(self.export_csv)
        buttons.addWidget(self.btn_refresh)
        buttons.addWidget(self.btn_export)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        shift_box = QGroupBox("Nhật ký vận hành theo ca (mới nhất trên cùng)", self)
        shift_layout = QVBoxLayout(shift_box)
        self.shift_table = QTableWidget(0, len(HEADERS_VI), shift_box)
        self.shift_table.setHorizontalHeaderLabels(HEADERS_VI)
        self.shift_table.horizontalHeader().setSectionResizeMode(
            QHeaderView.ResizeMode.ResizeToContents
        )
        self.shift_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        shift_layout.addWidget(self.shift_table)
        shift_buttons = QHBoxLayout()
        self.btn_shift_export = QPushButton("Xuất nhật ký ca CSV", shift_box)
        self.btn_shift_export.clicked.connect(self.export_shift_log)
        shift_buttons.addWidget(self.btn_shift_export)
        shift_buttons.addStretch(1)
        shift_layout.addLayout(shift_buttons)
        layout.addWidget(shift_box, 2)
        self.refresh_shift_log()

    def cph_series(self) -> tuple[list[float], list[float]]:
        """Cumulative components-per-hour at each placement (time, cph)."""
        if not self.context.loaded:
            return [], []
        times: list[float] = []
        values: list[float] = []
        for index, placement in enumerate(self.context.world.placements):
            elapsed = placement.sim_time
            if elapsed <= 0.0:
                continue
            times.append(elapsed)
            values.append((index + 1) / (elapsed / SECONDS_PER_HOUR))
        return times, values

    def refresh(self) -> None:
        """Rebuild the table and the CPH chart from the current world."""
        self.table.setRowCount(0)
        if not self.context.loaded:
            self.summary.setText("Mô phỏng chưa chạy")
            self.chart_curve.setData([], [])
            return
        world = self.context.world
        placements = list(world.placements)
        errors = sum(1 for event in world.events.events if event.category == "error")
        times, values = self.cph_series()
        cph = values[-1] if values else 0.0
        self.summary.setText(
            f"Đã đặt {len(placements)} linh kiện · {errors} lỗi · "
            f"CPH {cph:.0f} · t={world.clock.sim_time:.1f}s"
        )
        self.chart_curve.setData(times, values)
        for row, placement in enumerate(placements):
            self.table.insertRow(row)
            values_row = (
                placement.part_code,
                f"{placement.target_x_mm:.2f}",
                f"{placement.target_y_mm:.2f}",
                f"{placement.actual_x_mm:.2f}",
                f"{placement.actual_y_mm:.2f}",
                f"{placement.error_mm:.3f}",
            )
            for column, value in enumerate(values_row):
                self.table.setItem(row, column, QTableWidgetItem(value))

    def refresh_shift_log(self) -> list[JobRecord]:
        """Reload the shift log table from the user data directory."""
        records = load_records()
        self.shift_table.setRowCount(0)
        for row, record in enumerate(list(reversed(records))[:MAX_SHIFT_ROWS]):
            self.shift_table.insertRow(row)
            for column, value in enumerate(record.row()):
                self.shift_table.setItem(row, column, QTableWidgetItem(value))
        return records

    def export_shift_log(self) -> Path:
        """Export the shift log with Vietnamese headers and return the file path."""
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = export_csv(load_records(), reports_dir() / f"nhat_ky_ca_{stamp}.csv")
        QMessageBox.information(self, "Báo cáo", f"Đã xuất {path}")
        return path

    def export_csv(self) -> None:
        """Write the placement table to a timestamped CSV file."""
        if not self.context.loaded:
            QMessageBox.information(self, "Báo cáo", "Mô phỏng chưa chạy — chưa có dữ liệu")
            return
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = reports_dir() / f"report_{stamp}.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(COLUMNS)
            for row in range(self.table.rowCount()):
                writer.writerow(
                    [
                        csv_cell(self.table.item(row, column).text())
                        if self.table.item(row, column) is not None
                        else ""
                        for column in range(len(COLUMNS))
                    ]
                )
        QMessageBox.information(self, "Báo cáo", f"Đã xuất {path}")
