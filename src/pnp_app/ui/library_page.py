"""Component library page: package footprints stored in the user data directory."""
from __future__ import annotations

from pathlib import Path

import yaml
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pnp_studio.core.paths import atomic_write_text, user_data_dir

DEFAULT_PACKAGES: list[tuple[str, float, float, float]] = [
    ("0201", 0.3, 0.6, 0.3),
    ("0402", 0.5, 1.0, 0.5),
    ("0603", 0.8, 1.6, 0.8),
    ("0805", 1.25, 2.0, 1.1),
    ("1206", 1.6, 3.2, 1.1),
    ("SOT-23", 1.3, 2.9, 1.0),
    ("QFP-32", 7.0, 7.0, 1.4),
]

COLUMNS = ("Package", "Rộng (mm)", "Dài (mm)", "Cao (mm)")


def library_path() -> Path:
    """Where the package library is stored."""
    return user_data_dir() / "library.yaml"


class LibraryPage(QWidget):
    """Editable table of package footprints, saved to the user data directory."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()
        self.load()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        self.btn_add = QPushButton("Thêm", self)
        self.btn_add.clicked.connect(self.add_row)
        self.btn_remove = QPushButton("Xóa dòng", self)
        self.btn_remove.clicked.connect(self.remove_row)
        self.btn_save = QPushButton("Lưu", self)
        self.btn_save.clicked.connect(self.save)
        self.btn_reload = QPushButton("Tải lại", self)
        self.btn_reload.clicked.connect(self.load)
        buttons.addWidget(self.btn_add)
        buttons.addWidget(self.btn_remove)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_save)
        buttons.addWidget(self.btn_reload)
        layout.addLayout(buttons)

    def add_row(self, name: str = "MỚI", width: float = 1.0, length: float = 1.0, height: float = 1.0) -> None:
        """Append one package row."""
        row = self.table.rowCount()
        self.table.insertRow(row)
        for column, value in enumerate((name, f"{width:g}", f"{length:g}", f"{height:g}")):
            self.table.setItem(row, column, QTableWidgetItem(str(value)))

    def remove_row(self) -> None:
        """Remove the selected row."""
        row = self.table.currentRow()
        if row >= 0:
            self.table.removeRow(row)

    def packages(self) -> list[tuple[str, float, float, float]]:
        """Read the table into (name, width, length, height) tuples."""
        result: list[tuple[str, float, float, float]] = []
        for row in range(self.table.rowCount()):
            try:
                name = self.table.item(row, 0).text().strip()
                width = float(self.table.item(row, 1).text())
                length = float(self.table.item(row, 2).text())
                height = float(self.table.item(row, 3).text())
            except (AttributeError, ValueError):
                continue
            if name:
                result.append((name, width, length, height))
        return result

    def save(self) -> None:
        """Write the library to the user data directory."""
        data = {
            "packages": [
                {"name": name, "width_mm": width, "length_mm": length, "height_mm": height}
                for name, width, length, height in self.packages()
            ]
        }
        path = library_path()
        atomic_write_text(path, yaml.safe_dump(data, allow_unicode=True, sort_keys=False))
        QMessageBox.information(self, "Thư viện", f"Đã lưu {path}")

    def load(self) -> None:
        """Load the library, falling back to the built-in defaults."""
        path = library_path()
        packages = DEFAULT_PACKAGES
        if path.is_file():
            try:
                data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                packages = [
                    (
                        str(item["name"]),
                        float(item["width_mm"]),
                        float(item["length_mm"]),
                        float(item["height_mm"]),
                    )
                    for item in data.get("packages", [])
                ]
            except (yaml.YAMLError, KeyError, TypeError, ValueError):
                packages = DEFAULT_PACKAGES
        self.table.setRowCount(0)
        for name, width, length, height in packages:
            self.add_row(name, width, length, height)
