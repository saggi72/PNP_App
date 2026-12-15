"""Vietnamese labels and colours for machine states, shared by the pages."""
from __future__ import annotations

STATE_LABELS = {
    "DISCONNECTED": "Chưa kết nối",
    "CONNECTED": "Đã kết nối",
    "HOMING": "Đang home",
    "IDLE": "Sẵn sàng",
    "RUNNING": "Đang chạy",
    "PAUSED": "Tạm dừng",
    "ERROR": "Lỗi",
    "ESTOP": "Dừng khẩn cấp",
}

# Chip backgrounds under white bold text: every colour keeps >= 3:1 contrast
# (large-text WCAG AA) on both the light and the dark theme.
STATE_COLORS = {
    "DISCONNECTED": "#6b7280",
    "CONNECTED": "#1e88e5",
    "HOMING": "#e65100",
    "IDLE": "#43a047",
    "RUNNING": "#43a047",
    "PAUSED": "#e65100",
    "ERROR": "#e53935",
    "ESTOP": "#b71c1c",
}

CONNECTED_STATES = frozenset({"CONNECTED", "HOMING", "IDLE", "RUNNING", "PAUSED"})

# Foreground text colours (e.g. table cells) per theme, readable on the surface colour.
TEXT_STATUS_COLORS = {
    "light": {
        "muted": "#4b5563",
        "info": "#1565c0",
        "ok": "#2e7d32",
        "error": "#c62828",
        "warn": "#b45309",
    },
    "dark": {
        "muted": "#b0b8c4",
        "info": "#64b5f6",
        "ok": "#81c784",
        "error": "#ef9a9a",
        "warn": "#ffb74d",
    },
}


def text_color(kind: str, theme: str = "light") -> str:
    """Readable foreground colour for a status kind on the given theme."""
    colors = TEXT_STATUS_COLORS.get(theme, TEXT_STATUS_COLORS["light"])
    return colors.get(kind, colors["muted"])
