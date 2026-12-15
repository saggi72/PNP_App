"""Pure logic of the PnP operation screen: canvas mapping, part states, log lines (no Qt)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

JOG_STEPS_MM = (0.1, 1.0, 10.0, 25.0)
JOG_ROTATION_DEG = 15.0
FEEDER_BANK_WIDTH_MM = 60.0

# Runner step state -> (table label, palette colour key).
PART_STATES: dict[str, tuple[str, str]] = {
    "pending": ("PENDING", "accent"),
    "running": ("ĐANG GẮP", "warn"),
    "done": ("DONE", "ok"),
    "error": ("ERROR", "danger"),
    "skipped": ("SKIP", "muted"),
}


def part_state(state: str) -> tuple[str, str]:
    """Label and colour key for a placement state (unknown = pending)."""
    return PART_STATES.get(state, PART_STATES["pending"])


@dataclass(frozen=True)
class CanvasMapper:
    """Maps machine millimetres (Y up) to canvas pixels (Y down), keeping the aspect ratio."""

    x_min: float
    y_min: float
    x_max: float
    y_max: float
    width: float
    height: float
    margin: float = 16.0

    @property
    def scale(self) -> float:
        span_x = max(self.x_max - self.x_min, 1e-6)
        span_y = max(self.y_max - self.y_min, 1e-6)
        usable_w = max(self.width - 2 * self.margin, 1.0)
        usable_h = max(self.height - 2 * self.margin, 1.0)
        return min(usable_w / span_x, usable_h / span_y)

    def _offset(self) -> tuple[float, float]:
        scale = self.scale
        used_w = (self.x_max - self.x_min) * scale
        used_h = (self.y_max - self.y_min) * scale
        return (self.width - used_w) / 2.0, (self.height - used_h) / 2.0

    def to_canvas(self, x: float, y: float) -> tuple[float, float]:
        """Pixel position of a machine point."""
        ox, oy = self._offset()
        scale = self.scale
        return ox + (x - self.x_min) * scale, self.height - oy - (y - self.y_min) * scale

    def to_machine(self, px: float, py: float) -> tuple[float, float]:
        """Machine point under a pixel (inverse of :meth:`to_canvas`)."""
        ox, oy = self._offset()
        scale = self.scale
        return self.x_min + (px - ox) / scale, self.y_min + (self.height - oy - py) / scale

    def contains(self, x: float, y: float) -> bool:
        """True when the machine point lies inside the mapped area."""
        return self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max


def machine_area(
    x_limits: tuple[float, float], y_limits: tuple[float, float], bank: float = FEEDER_BANK_WIDTH_MM
) -> tuple[float, float, float, float]:
    """Area shown on the map: the travel plus a feeder bank strip left of X=0."""
    return (min(x_limits[0], 0.0) - bank, y_limits[0], x_limits[1], y_limits[1])


def grid_lines(low: float, high: float, step: float) -> list[float]:
    """Grid coordinates from ``low`` to ``high`` on multiples of ``step``."""
    if step <= 0:
        return []
    start = (int(low // step) + (0 if low % step == 0 else 1)) * step
    lines = []
    value = start
    while value <= high + 1e-9:
        lines.append(round(value, 6))
        value += step
    return lines


LOG_KINDS = {">": "sent", "<": "reply", "!": "error", "i": "info"}


def log_line(direction: str, text: str, when: datetime | None = None) -> tuple[str, str]:
    """``[HH:MM:SS] text`` and its kind (sent / reply / error / info)."""
    stamp = (when or datetime.now()).strftime("%H:%M:%S")
    kind = LOG_KINDS.get(direction, "info")
    lowered = text.lower()
    if kind == "reply" and lowered.startswith(("error", "alarm")):
        kind = "error"
    prefix = {"sent": ">> ", "reply": "<< ", "error": "!! ", "info": "-- "}[kind]
    return f"[{stamp}] {prefix}{text}", kind


def placed_count(states: list[str]) -> int:
    """Placements done or skipped."""
    return sum(1 for state in states if state in ("done", "skipped"))
