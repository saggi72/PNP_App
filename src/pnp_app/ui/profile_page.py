"""Machine profile page (engineer): list, edit as YAML, create, duplicate, delete, import, export."""
from __future__ import annotations

import importlib
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from pnp_app.ui.safety import Confirm, always_confirm
from pnp_studio.config.profile import SIMLAB_PROFILE_NAME, example_gcode_profile
from pnp_studio.config.profile_store import ProfileStore, dump_profile, parse_profile
from pnp_studio.core.errors import PnpError
from pnp_studio.transport.ports import list_serial_ports

AskText = Callable[[str, str, str], str | None]

REPO_ROOT = Path(__file__).resolve().parents[3]


def _profile_models_module() -> Any:
    """Import tools/pnp_models/profile_models from the repository checkout."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    return importlib.import_module("tools.pnp_models.profile_models")


def _ask_text(parent: QWidget) -> AskText:
    def ask(title: str, label: str, default: str) -> str | None:
        text, ok = QInputDialog.getText(parent, title, label, text=default)
        return text.strip() if ok and text.strip() else None

    return ask


class ProfilePage(QWidget):
    """Edit machine profiles; ``activate_requested`` asks the window to switch."""

    activate_requested = pyqtSignal(str)
    profiles_changed = pyqtSignal()

    def __init__(self, store: ProfileStore, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.store = store
        self.active_name = ""
        self.confirm: Confirm = always_confirm
        self.ask_text: AskText = _ask_text(self)
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        title = QLabel("Hồ sơ máy", self)
        title.setStyleSheet("font-size: 20px; font-weight: bold;")
        hint = QLabel(
            "Mỗi hồ sơ mô tả một máy: driver (sim/gcode), cổng serial, firmware (marlin/duet/grbl), "
            "trục, nozzle, van, cảm biến, camera, feeder. Sửa trực tiếp YAML rồi bấm Lưu.",
            self,
        )
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(hint)
        split = QSplitter(self)
        self.list = QListWidget(split)
        self.list.currentTextChanged.connect(self._show)
        self.editor = QPlainTextEdit(split)
        self.editor.setFont(QFont("Consolas", 10))
        split.addWidget(self.list)
        split.addWidget(self.editor)
        split.setSizes([220, 700])
        layout.addWidget(split, 1)
        self.status = QLabel("", self)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        buttons = QHBoxLayout()
        self.btn_new = self._button(buttons, "Tạo mới", self.create)
        self.btn_duplicate = self._button(buttons, "Nhân bản", self.duplicate)
        self.btn_save = self._button(buttons, "Lưu", self.save)
        self.btn_delete = self._button(buttons, "Xóa", self.delete)
        self.btn_import = self._button(buttons, "Nhập YAML", self.import_dialog)
        self.btn_export = self._button(buttons, "Xuất YAML", self.export_dialog)
        self.btn_ports = self._button(buttons, "Cổng COM", self.show_ports)
        self.btn_models = self._button(buttons, "Sinh model 3D từ hồ sơ", self.generate_models)
        buttons.addStretch(1)
        self.btn_activate = self._button(buttons, "Dùng hồ sơ này", self.activate)
        self.btn_activate.setObjectName("primary")
        layout.addLayout(buttons)

    def _button(self, row: QHBoxLayout, text: str, slot: Callable[[], object]) -> QPushButton:
        button = QPushButton(text, self)
        button.setMinimumHeight(40)
        button.clicked.connect(lambda _=False: slot())
        row.addWidget(button)
        return button

    # -- list -------------------------------------------------------------------
    def refresh(self, select: str = "") -> None:
        """Reload the profile names and keep (or set) the selection."""
        current = select or self.selected()
        self.list.blockSignals(True)
        self.list.clear()
        for name in self.store.names():
            self.list.addItem(f"{name}  ✔" if name == self.active_name else name)
        self.list.blockSignals(False)
        names = self.store.names()
        row = names.index(current) if current in names else (0 if names else -1)
        self.list.setCurrentRow(row)
        self._show()

    def selected(self) -> str:
        """Name of the selected profile ('' when none)."""
        item = self.list.currentItem()
        return item.text().removesuffix("  ✔") if item is not None else ""

    def set_active(self, name: str) -> None:
        """Mark the profile in use."""
        self.active_name = name
        self.refresh()

    def _show(self, _text: str = "") -> None:
        name = self.selected()
        if not name:
            self.editor.clear()
            return
        try:
            self.editor.setPlainText(dump_profile(self.store.load(name)))
            self.status.setText("")
        except PnpError as exc:
            self.status.setText(str(exc))
        self.btn_delete.setEnabled(name not in (SIMLAB_PROFILE_NAME, self.active_name))

    # -- actions ----------------------------------------------------------------
    def save(self) -> bool:
        """Validate the editor text and store it (renaming saves under the new name)."""
        try:
            profile = parse_profile(self.editor.toPlainText(), "trình soạn")
        except PnpError as exc:
            self.status.setText(f"Không lưu được: {exc}")
            return False
        self.store.save(profile)
        self.status.setText(f"Đã lưu hồ sơ {profile.name!r} (bản cũ được sao lưu)")
        self.refresh(profile.name)
        self.profiles_changed.emit()
        return True

    def create(self) -> str | None:
        """New G-code profile from the editable example."""
        name = self.ask_text("Hồ sơ mới", "Tên hồ sơ:", "Máy PnP mới")
        if name is None:
            return None
        if self.store.exists(name):
            self.status.setText(f"Hồ sơ {name!r} đã có")
            return None
        self.store.save(example_gcode_profile(name))
        self.refresh(name)
        self.profiles_changed.emit()
        return name

    def duplicate(self) -> str | None:
        """Copy the selected profile under a new name."""
        source = self.selected()
        if not source:
            return None
        name = self.ask_text("Nhân bản", "Tên hồ sơ mới:", f"{source} (bản sao)")
        if name is None:
            return None
        try:
            self.store.duplicate(source, name)
        except PnpError as exc:
            self.status.setText(str(exc))
            return None
        self.refresh(name)
        self.profiles_changed.emit()
        return name

    def delete(self) -> bool:
        """Delete the selected profile (not SimLab, not the one in use)."""
        name = self.selected()
        if not name or name in (SIMLAB_PROFILE_NAME, self.active_name):
            return False
        if not self.confirm("Xóa hồ sơ", f"Xóa hồ sơ {name!r}? Một bản sao lưu được giữ lại."):
            return False
        self.store.delete(name)
        self.refresh()
        self.profiles_changed.emit()
        return True

    def import_file(self, path: Path) -> str | None:
        """Import a YAML profile file."""
        try:
            profile = self.store.import_file(path)
        except PnpError as exc:
            self.status.setText(str(exc))
            return None
        self.refresh(profile.name)
        self.profiles_changed.emit()
        return profile.name

    def import_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Nhập hồ sơ", "", "YAML (*.yaml *.yml)")
        if path:
            self.import_file(Path(path))

    def export_dialog(self) -> None:
        name = self.selected()
        if not name:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Xuất hồ sơ", self.store.path_for(name).name, "YAML (*.yaml)"
        )
        if path:
            self.store.export_file(name, Path(path))
            QMessageBox.information(self, "Hồ sơ máy", f"Đã xuất {path}")

    def show_ports(self) -> str:
        """List the serial ports of this computer in the status line."""
        ports = list_serial_ports()
        text = (
            "Cổng serial: " + "; ".join(port.label() for port in ports)
            if ports
            else "Không thấy cổng serial nào (cắm cáp USB của bo điều khiển rồi bấm lại)"
        )
        self.status.setText(text)
        return text

    def generate_models(
        self, out_dir: Path | None = None, layout_path: Path | None = None
    ) -> Path | None:
        """Build the 3D model set and SimLab layout of the selected profile."""
        name = self.selected()
        if not name:
            return None
        try:
            profile = self.store.load(name)
            profile_models = _profile_models_module()
            files, layout = profile_models.generate(profile, out_dir, layout_path)
        except Exception as exc:  # noqa: BLE001 - shown to the engineer
            self.status.setText(f"Không sinh được model: {exc}")
            return None
        self.status.setText(
            f"Đã sinh {len(files)} model ({', '.join(files)}) và layout {layout} — "
            "mở layout này trong SimLab để xem."
        )
        return layout

    def activate(self) -> None:
        """Ask the window to switch to the selected profile."""
        name = self.selected()
        if name:
            self.activate_requested.emit(name)
