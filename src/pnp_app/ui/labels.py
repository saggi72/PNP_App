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

STATE_COLORS = {
    "DISCONNECTED": "#888888",
    "CONNECTED": "#1e88e5",
    "HOMING": "#fb8c00",
    "IDLE": "#43a047",
    "RUNNING": "#43a047",
    "PAUSED": "#fb8c00",
    "ERROR": "#e53935",
    "ESTOP": "#b71c1c",
}

CONNECTED_STATES = frozenset({"CONNECTED", "HOMING", "IDLE", "RUNNING", "PAUSED"})
