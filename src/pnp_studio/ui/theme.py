"""Friendly theme shared by the Studio, SimLab and unified windows.

One stylesheet keeps the three windows consistent: soft background, rounded
cards, a blue accent for primary actions and a red accent for E-STOP. The
colours come from a :class:`Palette` (light by default) and every font size is
multiplied by ``font_scale`` so the app can switch to large text.
"""
from __future__ import annotations

from dataclasses import dataclass

from PyQt6.QtGui import QColor, QFont, QPalette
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

BASE_FONT_PX = 13


@dataclass(frozen=True)
class Palette:
    """Colours of one theme."""

    name: str
    accent: str
    accent_hover: str
    bg: str
    surface: str
    text: str
    muted: str
    border: str
    danger: str
    ok: str
    hover: str
    grid: str
    on_accent: str = "#ffffff"
    # Operator HMI extras (OpenPnP-like dense panels).
    card: str = "#eef1f5"
    button: str = "#ffffff"
    button_hover: str = "#e3f2fd"
    warn: str = "#b45309"
    dro: str = "#1565c0"
    canvas: str = "#fafbfc"

    @property
    def dark(self) -> bool:
        return self.name == "dark"


LIGHT = Palette(
    name="light",
    accent=ACCENT,
    accent_hover=ACCENT_HOVER,
    bg=BG,
    surface=SURFACE,
    text=TEXT,
    muted=MUTED,
    border=BORDER,
    danger=DANGER,
    ok=OK,
    hover="#e3f2fd",
    grid="#eef1f5",
)

DARK = Palette(
    name="dark",
    accent="#2f81f7",
    accent_hover="#58a6ff",
    bg="#181a1f",
    surface="#1e2229",
    text="#e6e8ed",
    muted="#9aa2b1",
    border="#343b48",
    danger="#da3633",
    ok="#2ea043",
    hover="#38404f",
    grid="#242933",
    card="#242933",
    button="#2d333f",
    button_hover="#38404f",
    warn="#d29922",
    dro="#58a6ff",
    canvas="#111317",
)

PALETTES = {LIGHT.name: LIGHT, DARK.name: DARK}

_current: list[Palette] = [LIGHT]
_scale: list[float] = [1.0]


def current_palette() -> Palette:
    """Palette applied by the last :func:`apply_theme` call."""
    return _current[0]


def current_font_scale() -> float:
    """Font scale applied by the last :func:`apply_theme` call."""
    return _scale[0]


def build_stylesheet(p: Palette = LIGHT, font_scale: float = 1.0) -> str:
    """Stylesheet for a palette and font scale."""

    def px(size: int) -> int:
        return max(round(size * font_scale), 1)

    # Only force a base size when scaling, so the default look keeps the system font.
    base_font = f"\n    font-size: {px(BASE_FONT_PX)}px;" if font_scale != 1.0 else ""

    return f"""
QMainWindow, QDialog {{
    background: {p.bg};
}}
QWidget {{
    color: {p.text};{base_font}
}}
QLabel#muted {{
    color: {p.muted};
}}
QListWidget#sidebar {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 8px;
    padding: 6px;
    outline: 0;
    font-size: {px(14)}px;
}}
QListWidget#sidebar::item {{
    padding: 10px 12px;
    border-radius: 6px;
    margin: 2px 0;
}}
QListWidget#sidebar::item:selected {{
    background: {p.accent};
    color: {p.on_accent};
}}
QListWidget#sidebar::item:hover {{
    background: {p.hover};
}}
QPushButton {{
    background: {p.button};
    border: 1px solid {p.border};
    border-radius: 6px;
    padding: 6px 14px;
}}
QPushButton:hover {{
    border-color: {p.accent};
    color: {p.accent};
}}
QPushButton:pressed {{
    background: {p.hover};
}}
QLabel#warningText {{
    color: {p.warn};
    font-weight: bold;
}}
QFrame#hmiPanel {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 0px;
}}
QLabel#hmiHeader {{
    background: {p.card};
    color: {p.text};
    font-weight: bold;
    padding: 4px 8px;
    border-bottom: 1px solid {p.border};
}}
QLabel#dro {{
    background: {p.canvas};
    color: {p.dro};
    font-family: Consolas, "Courier New", monospace;
    font-size: {px(18)}px;
    font-weight: bold;
    padding: 2px 8px;
    border: 1px solid {p.border};
}}
QLabel#hmiBadgeOk {{
    color: {p.ok};
    font-family: Consolas, monospace;
    font-weight: bold;
}}
QLabel#hmiBadgeBad {{
    color: {p.danger};
    font-family: Consolas, monospace;
    font-weight: bold;
}}
QPlainTextEdit#hmiLog, QTextEdit#hmiLog, QTableWidget#hmiTable {{
    background: {p.canvas};
    font-family: Consolas, "Courier New", monospace;
}}
QPushButton[active="true"] {{
    background: {p.accent};
    color: {p.on_accent};
    border-color: {p.accent};
}}
QPushButton[on="true"] {{
    background: {p.ok};
    color: {p.on_accent};
    border-color: {p.ok};
}}
QPushButton#primary {{
    background: {p.accent};
    color: {p.on_accent};
    border: none;
    font-weight: bold;
}}
QPushButton#primary:hover {{
    background: {p.accent_hover};
}}
QPushButton#danger {{
    background: {p.danger};
    color: {p.on_accent};
    border: none;
    font-weight: bold;
    padding: 8px 20px;
}}
QGroupBox {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 8px;
    margin-top: 14px;
    padding: 10px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 12px;
    padding: 0 4px;
    color: {p.muted};
    font-weight: bold;
}}
QTableWidget {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 6px;
    gridline-color: {p.grid};
}}
QHeaderView::section {{
    background: {p.grid};
    border: none;
    padding: 6px;
    font-weight: bold;
}}
QStatusBar {{
    background: {p.surface};
    border-top: 1px solid {p.border};
}}
QToolBar {{
    background: {p.surface};
    border-bottom: 1px solid {p.border};
    spacing: 6px;
    padding: 4px;
}}
QTabWidget::pane {{
    border: 1px solid {p.border};
    border-radius: 6px;
    background: {p.surface};
}}
QTabBar::tab {{
    padding: 8px 16px;
    border-radius: 6px 6px 0 0;
}}
QTabBar::tab:selected {{
    background: {p.surface};
    color: {p.accent};
    font-weight: bold;
}}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: {p.surface};
    border: 1px solid {p.border};
    border-radius: 6px;
    padding: 4px 8px;
}}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {p.accent};
}}
"""


STYLESHEET = build_stylesheet()


def _qpalette(p: Palette) -> QPalette:
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: p.bg,
        QPalette.ColorRole.WindowText: p.text,
        QPalette.ColorRole.Base: p.surface,
        QPalette.ColorRole.AlternateBase: p.grid,
        QPalette.ColorRole.Text: p.text,
        QPalette.ColorRole.Button: p.surface,
        QPalette.ColorRole.ButtonText: p.text,
        QPalette.ColorRole.ToolTipBase: p.surface,
        QPalette.ColorRole.ToolTipText: p.text,
        QPalette.ColorRole.Highlight: p.accent,
        QPalette.ColorRole.HighlightedText: p.on_accent,
        QPalette.ColorRole.PlaceholderText: p.muted,
        QPalette.ColorRole.Link: p.accent_hover,
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    return palette


def apply_theme(
    app: QApplication | None, palette: Palette = LIGHT, font_scale: float = 1.0
) -> None:
    """Apply a palette and font scale to the whole application."""
    _current[0] = palette
    _scale[0] = font_scale
    if app is None:
        return
    base = app.property("pnp_base_font")
    if not isinstance(base, QFont):
        base = QFont(app.font())
        app.setProperty("pnp_base_font", base)
    font = QFont(base)
    if base.pointSizeF() > 0:
        font.setPointSizeF(base.pointSizeF() * font_scale)
    app.setFont(font)
    app.setPalette(_qpalette(palette))
    app.setStyleSheet(build_stylesheet(palette, font_scale))
