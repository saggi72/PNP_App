"""Trace view: motion, feeder and camera lines with time, filter and export."""
from __future__ import annotations

import csv
from pathlib import Path

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

MAX_LINES = 5000


class TraceView(QWidget):
    """Chronological trace of every command and reply seen by the servers."""

    line_received = pyqtSignal(float, str, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._paused = False
        self._lines: list[tuple[float, str, str]] = []
        self._pending: list[tuple[float, str, str]] = []
        self.view = QPlainTextEdit(self)
        self.view.setReadOnly(True)
        self.view.setMaximumBlockCount(MAX_LINES)
        self.filter = QLineEdit(self)
        self.filter.setPlaceholderText("Lọc theo từ khóa")
        self.filter.setToolTip("Chỉ hiện các dòng chứa từ khóa này")
        self.pause_box = QCheckBox("Tạm dừng", self)
        self.pause_box.setToolTip("Ngừng cập nhật trace; các dòng mới được giữ lại")
        self.export_button = QPushButton("Xuất CSV", self)
        self.export_button.setToolTip("Xuất toàn bộ trace ra file CSV")
        top = QHBoxLayout()
        top.addWidget(self.filter)
        top.addWidget(self.pause_box)
        top.addWidget(self.export_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addLayout(top)
        layout.addWidget(self.view)
        self.line_received.connect(self._on_line)
        self.filter.textChanged.connect(self._rebuild)
        self.pause_box.toggled.connect(self._on_pause_toggled)
        self.export_button.clicked.connect(self._export)

    def _on_line(self, sim_time: float, source: str, text: str) -> None:
        entry = (sim_time, source, text)
        self._lines.append(entry)
        if len(self._lines) > MAX_LINES:
            self._lines = self._lines[-MAX_LINES:]
        if self._paused:
            self._pending.append(entry)
            return
        if self._matches(entry):
            self.view.appendPlainText(self._format(entry))

    def _on_pause_toggled(self, paused: bool) -> None:
        self._paused = paused
        if not paused and self._pending:
            self._pending.clear()
            self._rebuild()

    def _matches(self, entry: tuple[float, str, str]) -> bool:
        needle = self.filter.text().strip().lower()
        if not needle:
            return True
        return needle in entry[2].lower() or needle in entry[1].lower()

    @staticmethod
    def _format(entry: tuple[float, str, str]) -> str:
        sim_time, source, text = entry
        return f"[{sim_time:9.3f}] {source:8s} {text}"

    def _rebuild(self) -> None:
        self.view.clear()
        for entry in self._lines:
            if self._matches(entry):
                self.view.appendPlainText(self._format(entry))

    def _export(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Xuất trace", "", "CSV (*.csv)")
        if not path:
            return
        with Path(path).open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["sim_time", "source", "text"])
            for sim_time, source, text in self._lines:
                writer.writerow([f"{sim_time:.6f}", source, text])

    def line_count(self) -> int:
        """Number of recorded lines."""
        return len(self._lines)

    def visible_text(self) -> str:
        """The text currently shown in the view."""
        return self.view.toPlainText()
