"""Feeder page: feeders and rails of the current layout, with tape feeding."""
from __future__ import annotations

from PyQt6.QtWidgets import (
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

from pnp_simlab.engine.world import FeederEmptyError, FeederJamError
from pnp_simlab.model.components import FeederRail, StripFeeder, TapeFeeder
from pnp_simlab.servers.line_server import SimContext

COLUMNS = (
    "Id",
    "Loại",
    "X (mm)",
    "Y (mm)",
    "Slot",
    "Bề rộng (mm)",
    "Linh kiện",
    "Còn lại",
    "Nạp",
)


class FeederPage(QWidget):
    """Table of the feeders in the current layout with a feed button per row."""

    def __init__(self, context: SimContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.summary = QLabel("", self)
        layout.addWidget(self.summary)
        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        self.btn_refresh = QPushButton("Làm mới", self)
        self.btn_refresh.clicked.connect(self.refresh)
        buttons.addWidget(self.btn_refresh)
        buttons.addStretch(1)
        layout.addLayout(buttons)

    def remaining(self, feeder_id: str) -> str:
        """Remaining part count of a feeder, or '-' before the world is built."""
        if not self.context.loaded:
            return "-"
        feeder = self.context.world.feeders.get(feeder_id)
        return str(feeder.count) if feeder is not None else "-"

    def feed(self, feeder_id: str) -> bool:
        """Advance one feeder by one pocket; returns True on success."""
        if not self.context.loaded:
            QMessageBox.information(self, "Feeder", "Mô phỏng chưa chạy")
            return False
        try:
            self.context.world.feed(feeder_id)
        except FeederJamError:
            QMessageBox.warning(self, "Feeder", f"Feeder {feeder_id} bị kẹt")
            return False
        except FeederEmptyError:
            QMessageBox.warning(self, "Feeder", f"Feeder {feeder_id} đã hết linh kiện")
            return False
        except KeyError:
            QMessageBox.warning(self, "Feeder", f"Không có feeder {feeder_id}")
            return False
        self.refresh()
        return True

    def refresh(self) -> None:
        """Rebuild the table from the layout of the context."""
        feeders: list[tuple[str, str, float, float, str, str, str]] = []
        rails = 0
        for component in self.context.layout.components:
            if isinstance(component, FeederRail):
                rails += 1
            elif isinstance(component, TapeFeeder):
                feeders.append(
                    (
                        component.id,
                        "Băng điện",
                        component.x_mm,
                        component.y_mm,
                        str(component.slot),
                        str(component.width_mm),
                        component.part_code,
                    )
                )
            elif isinstance(component, StripFeeder):
                feeders.append(
                    (
                        component.id,
                        "Dải",
                        component.x_mm,
                        component.y_mm,
                        "-",
                        "-",
                        component.part_code,
                    )
                )
        self.table.setRowCount(0)
        for row, values in enumerate(feeders):
            self.table.insertRow(row)
            for column, value in enumerate(values):
                if isinstance(value, float):
                    value = f"{value:.1f}"
                self.table.setItem(row, column, QTableWidgetItem(str(value)))
            feeder_id = values[0]
            self.table.setItem(
                row, 7, QTableWidgetItem(self.remaining(feeder_id))
            )
            button = QPushButton("Nạp", self.table)
            button.clicked.connect(
                lambda checked=False, fid=feeder_id: self.feed(fid)
            )
            self.table.setCellWidget(row, 8, button)
        self.summary.setText(f"{len(feeders)} feeder · {rails} thanh gá")
