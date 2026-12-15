"""Settings page (engineer): display, maintenance warning, engineer PIN, backup and restore.

Machine limits (speed, acceleration, safe Z, timeouts) live in the machine
profile; this page links there instead of duplicating them.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pnp_app.backup import BackupError, create_backup, read_manifest, restore_backup
from pnp_app.pin import hash_pin, uses_factory_pin, valid_pin
from pnp_app.prefs import UiPrefs, save_prefs
from pnp_app.ui.safety import Confirm, always_confirm
from pnp_studio.core.paths import user_data_dir


class SettingsPage(QWidget):
    """App-wide settings that are not part of a machine profile."""

    dark_theme_changed = pyqtSignal(bool)
    large_font_changed = pyqtSignal(bool)
    open_profile = pyqtSignal()
    restored = pyqtSignal(str)

    def __init__(self, prefs: UiPrefs, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.prefs = prefs
        self.confirm: Confirm = always_confirm
        self.data_dir: Callable[[], Path] = user_data_dir
        self._build_ui()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        display = QGroupBox("Giao diện", self)
        form = QFormLayout(display)
        self.check_dark = QCheckBox("Giao diện tối", display)
        self.check_dark.toggled.connect(self.dark_theme_changed.emit)
        self.check_large = QCheckBox("Cỡ chữ lớn (×1.25)", display)
        self.check_large.toggled.connect(self.large_font_changed.emit)
        self.language = QComboBox(display)
        self.language.addItem("Tiếng Việt")
        self.language.setEnabled(False)
        self.language.setToolTip("Hiện chỉ có tiếng Việt")
        form.addRow(self.check_dark)
        form.addRow(self.check_large)
        form.addRow("Ngôn ngữ:", self.language)
        layout.addWidget(display)

        machine = QGroupBox("Máy và bảo trì", self)
        machine_form = QFormLayout(machine)
        self.warn_ratio = QDoubleSpinBox(machine)
        self.warn_ratio.setRange(0.0, 100.0)
        self.warn_ratio.setSuffix(" % chu kỳ còn lại")
        self.warn_ratio.setDecimals(0)
        self.warn_ratio.valueChanged.connect(self._save_warn_ratio)
        machine_form.addRow("Nhắc bảo trì khi còn:", self.warn_ratio)
        note = QLabel(
            "Giới hạn tốc độ/gia tốc từng trục, safe-Z, timeout lệnh và cổng serial nằm trong "
            "hồ sơ máy.",
            machine,
        )
        note.setWordWrap(True)
        self.btn_profile = QPushButton("Mở Hồ sơ máy", machine)
        self.btn_profile.clicked.connect(self.open_profile.emit)
        machine_form.addRow(note)
        machine_form.addRow(self.btn_profile)
        layout.addWidget(machine)

        pin_box = QGroupBox("PIN kỹ sư", self)
        pin_layout = QFormLayout(pin_box)
        self.pin_warning = QLabel("", pin_box)
        self.pin_warning.setObjectName("warningText")
        self.pin_warning.setWordWrap(True)
        self.pin_new = QLineEdit(pin_box)
        self.pin_new.setEchoMode(QLineEdit.EchoMode.Password)
        self.pin_new.setPlaceholderText("4–12 chữ số")
        self.pin_again = QLineEdit(pin_box)
        self.pin_again.setEchoMode(QLineEdit.EchoMode.Password)
        self.btn_pin = QPushButton("Đổi PIN", pin_box)
        self.btn_pin.clicked.connect(lambda: self.change_pin(self.pin_new.text(), self.pin_again.text()))
        self.pin_status = QLabel("", pin_box)
        pin_layout.addRow(self.pin_warning)
        pin_layout.addRow("PIN mới:", self.pin_new)
        pin_layout.addRow("Nhập lại:", self.pin_again)
        pin_layout.addRow(self.btn_pin)
        pin_layout.addRow(self.pin_status)
        layout.addWidget(pin_box)

        backup = QGroupBox("Sao lưu dữ liệu người dùng", self)
        row = QHBoxLayout(backup)
        self.btn_backup = QPushButton("Sao lưu ra .zip…", backup)
        self.btn_backup.clicked.connect(self.backup_dialog)
        self.btn_restore = QPushButton("Khôi phục từ .zip…", backup)
        self.btn_restore.clicked.connect(self.restore_dialog)
        self.backup_status = QLabel("", backup)
        self.backup_status.setWordWrap(True)
        row.addWidget(self.btn_backup)
        row.addWidget(self.btn_restore)
        row.addWidget(self.backup_status, 1)
        layout.addWidget(backup)
        layout.addStretch(1)

    def refresh(self) -> None:
        """Show the current preferences."""
        for box, value in ((self.check_dark, self.prefs.dark_theme),
                           (self.check_large, self.prefs.large_font)):
            box.blockSignals(True)
            box.setChecked(value)
            box.blockSignals(False)
        self.warn_ratio.blockSignals(True)
        self.warn_ratio.setValue(round(self.prefs.maintenance_warn_ratio * 100))
        self.warn_ratio.blockSignals(False)
        factory = uses_factory_pin(self.prefs.engineer_pin_hash)
        self.pin_warning.setText(
            "⚠ Đang dùng PIN mặc định của nhà sản xuất (1234). Hãy đổi PIN ngay." if factory else ""
        )
        self.pin_warning.setVisible(factory)

    def _save_warn_ratio(self, percent: float) -> None:
        self.prefs.maintenance_warn_ratio = percent / 100.0
        save_prefs(self.prefs)

    def change_pin(self, pin: str, again: str) -> bool:
        """Store the hash of a new engineer PIN."""
        if not valid_pin(pin):
            self.pin_status.setText("PIN phải gồm 4–12 chữ số")
            return False
        if pin != again:
            self.pin_status.setText("Hai lần nhập không khớp")
            return False
        self.prefs.engineer_pin_hash = hash_pin(pin)
        save_prefs(self.prefs)
        self.pin_new.clear()
        self.pin_again.clear()
        self.pin_status.setText("Đã đổi PIN kỹ sư")
        self.refresh()
        return True

    # -- backup -------------------------------------------------------------------
    def backup_to(self, archive: Path) -> str:
        info = create_backup(self.data_dir(), archive)
        message = f"Đã sao lưu {info.files} tệp ({info.total_bytes // 1024} KB) vào {archive}"
        self.backup_status.setText(message)
        return message

    def backup_dialog(self) -> None:
        name = f"mspnp_sao_luu_{datetime.now():%Y%m%d_%H%M}.zip"
        path, _ = QFileDialog.getSaveFileName(self, "Sao lưu", name, "Zip (*.zip)")
        if path:
            self.backup_to(Path(path))

    def restore_from(self, archive: Path) -> bool:
        """Validate, confirm, then restore (the current data is zipped first)."""
        try:
            _manifest, info = read_manifest(archive)
        except (BackupError, OSError) as exc:
            self.backup_status.setText(f"Không khôi phục: {exc}")
            return False
        if not self.confirm(
            "Khôi phục dữ liệu",
            f"Khôi phục {info.files} tệp từ bản sao lưu {info.created} (app {info.app_version})?\n"
            "Tệp trùng tên sẽ bị ghi đè; dữ liệu hiện tại được sao lưu trước vào thư mục backups. "
            "Khởi động lại app sau khi khôi phục.",
        ):
            return False
        try:
            safety = restore_backup(archive, self.data_dir())
        except (BackupError, OSError) as exc:
            self.backup_status.setText(f"Không khôi phục: {exc}")
            return False
        message = f"Đã khôi phục {info.files} tệp. Bản dữ liệu cũ: {safety}. Hãy khởi động lại app."
        self.backup_status.setText(message)
        self.restored.emit(message)
        return True

    def restore_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Khôi phục", "", "Zip (*.zip)")
        if path:
            self.restore_from(Path(path))
