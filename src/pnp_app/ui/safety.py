"""Operator safety helpers: access roles, the E-STOP banner and confirmations."""
from __future__ import annotations

import os
from collections.abc import Callable
from enum import Enum

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QWidget

from pnp_app.pin import DEFAULT_ENGINEER_PIN, PIN_ENV_VAR, check_pin

__all__ = ["DEFAULT_ENGINEER_PIN", "PIN_ENV_VAR"]

Confirm = Callable[[str, str], bool]


class Role(str, Enum):
    """Who is using the app; decides which pages are visible."""

    OPERATOR = "operator"
    ENGINEER = "engineer"


# Pages an operator may open. Everything else needs the engineer role.
OPERATOR_PAGES = frozenset(
    {"Bảng điều khiển", "Vận hành", "Chuẩn bị chạy", "Job", "Chạy", "Bảo trì", "Báo cáo", "Trợ giúp"}
)


def engineer_pin() -> str:
    """PIN for the engineer role; override with the ``PNP_ENGINEER_PIN`` variable."""
    return os.environ.get(PIN_ENV_VAR) or DEFAULT_ENGINEER_PIN


class AccessControl(QObject):
    """Current role plus PIN-protected switch to the engineer role."""

    role_changed = pyqtSignal(object)

    def __init__(self, role: Role = Role.OPERATOR, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._role = role
        # Returns the stored PIN hash ("" = factory PIN / environment variable).
        self.pin_hash: Callable[[], str] = str

    @property
    def role(self) -> Role:
        return self._role

    def can_open(self, page_title: str) -> bool:
        """True when the current role may open the page."""
        return self._role is Role.ENGINEER or page_title in OPERATOR_PAGES

    def unlock(self, pin: str) -> bool:
        """Switch to the engineer role when the PIN is right."""
        if not check_pin(pin, self.pin_hash()):
            return False
        self._set(Role.ENGINEER)
        return True

    def lock(self) -> None:
        """Back to the operator role."""
        self._set(Role.OPERATOR)

    def _set(self, role: Role) -> None:
        if role is not self._role:
            self._role = role
            self.role_changed.emit(role)


def ask_confirmation(parent: QWidget | None, title: str, text: str) -> bool:
    """Modal Yes/No box, defaulting to No."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(title)
    box.setText(text)
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    box.setDefaultButton(QMessageBox.StandardButton.No)
    return box.exec() == QMessageBox.StandardButton.Yes


def always_confirm(_title: str, _text: str) -> bool:
    """Confirmation used where no dialog is wanted (tests, headless runs)."""
    return True


class EstopBanner(QFrame):
    """Red full-width banner shown while the machine is in E-STOP."""

    reset_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("estopBanner")
        self.setStyleSheet(
            "#estopBanner { background: #b71c1c; }"
            "#estopBanner QLabel { color: white; font-size: 20px; font-weight: bold; }"
            "#estopBanner QPushButton { background: white; color: #b71c1c;"
            " font-size: 16px; font-weight: bold; padding: 8px 24px; min-height: 40px; }"
        )
        layout = QHBoxLayout(self)
        self.label = QLabel("DỪNG KHẨN CẤP — máy đã dừng, van đã tắt", self)
        self.reset_button = QPushButton("Reset", self)
        self.reset_button.clicked.connect(self.reset_requested)
        layout.addWidget(self.label, 1)
        layout.addWidget(self.reset_button)
        self.hide()

    def set_state(self, state: str) -> None:
        """Show the banner only for the ESTOP state."""
        self.setVisible(state == "ESTOP")
