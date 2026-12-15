"""Friendly light theme shared by the Studio, SimLab and unified windows.

One stylesheet keeps the three windows consistent: soft background, rounded
cards, a blue accent for primary actions and a red accent for E-STOP. Icons in
the sidebar come from the Qt standard set, so no image assets are needed.
"""
from __future__ import annotations

from PyQt6.QtWidgets import QApplication

ACCENT = "#1565c0"
ACCENT_HOVER = "#1e88e5"
BG = "#f5f7fa"
SURFACE = "#ffffff"
TEXT = "#1f2933"
MUTED = "#6b7280"
BORDER = "#d7dde5"
DANGER = "#c62828"
OK = "#2e7d32"

STYLESHEET = f"""
QMainWindow, QDialog {{
    background: {BG};
}}
QWidget {{
    color: {TEXT};
}}
QListWidget#sidebar {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 8px;
    padding: 6px;
    font-size: 14px;
}}
QListWidget#sidebar::item {{
    padding: 10px 12px;
    border-radius: 6px;
    margin: 2px 0;
}}
QListWidget#sidebar::item:selected {{
    background: {ACCENT};
    color: white;
}}
QListWidget#sidebar::item:hover {{
    background: #e3f2fd;
}}
QPushButton {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 6px 14px;
}}
QPushButton:hover {{
    border-color: {ACCENT};
    color: {ACCENT};
}}
QPushButton:pressed {{
    background: #e3f2fd;
}}
QPushButton#primary {{
    background: {ACCENT};
    color: white;
    border: none;
    font-weight: bold;
}}
QPushButton#primary:hover {{
    background: {ACCENT_HOVER};
}}
QPushButton#danger {{
    background: {DANGER};
    color: white;
    border: none;
    font-weight: bold;
    padding: 8px 20px;
}}
QGroupBox {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 8px;
    margin-top: 14px;
    padding: 10px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 4px;
    color: {MUTED};
    font-weight: bold;
}}
QTableWidget {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    gridline-color: #eef1f5;
}}
QHeaderView::section {{
    background: #eef1f5;
    border: none;
    padding: 6px;
    font-weight: bold;
}}
QStatusBar {{
    background: {SURFACE};
    border-top: 1px solid {BORDER};
}}
QToolBar {{
    background: {SURFACE};
    border-bottom: 1px solid {BORDER};
    spacing: 6px;
    padding: 4px;
}}
QTabWidget::pane {{
    border: 1px solid {BORDER};
    border-radius: 6px;
    background: {SURFACE};
}}
QTabBar::tab {{
    padding: 8px 16px;
    border-radius: 6px 6px 0 0;
}}
QTabBar::tab:selected {{
    background: {SURFACE};
    color: {ACCENT};
    font-weight: bold;
}}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: 6px;
    padding: 4px 8px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {ACCENT};
}}
"""


def apply_theme(app: QApplication | None) -> None:
    """Apply the shared friendly light theme to the whole application."""
    if app is not None:
        app.setStyleSheet(STYLESHEET)
