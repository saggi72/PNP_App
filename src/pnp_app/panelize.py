"""Panelization: repeat a board's placements over an N x M panel, skipping bad boards."""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Panel:
    """``columns`` x ``rows`` boards at ``pitch_x`` / ``pitch_y`` mm; board (0, 0) is the design."""

    columns: int = 1
    rows: int = 1
    pitch_x_mm: float = 0.0
    pitch_y_mm: float = 0.0
    skip: frozenset[tuple[int, int]] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if self.columns < 1 or self.rows < 1:
            raise ValueError("panel needs at least one column and one row")

    def boards(self) -> list[tuple[int, int]]:
        """(column, row) of every board to populate, row by row."""
        return [
            (column, row)
            for row in range(self.rows)
            for column in range(self.columns)
            if (column, row) not in self.skip
        ]

    @property
    def board_count(self) -> int:
        return len(self.boards())


def parse_skip(text: str) -> frozenset[tuple[int, int]]:
    """Read bad boards written as ``c,r; c,r`` (1-based, as printed on the panel)."""
    result: set[tuple[int, int]] = set()
    for chunk in text.replace("\n", ";").split(";"):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = [p.strip() for p in chunk.split(",")]
        if len(parts) != 2:
            raise ValueError(f"vị trí bản lỗi không hợp lệ: {chunk!r}")
        column, row = int(parts[0]), int(parts[1])
        if column < 1 or row < 1:
            raise ValueError(f"vị trí bản lỗi phải từ 1: {chunk!r}")
        result.add((column - 1, row - 1))
    return frozenset(result)


def panelize(
    steps: Sequence[dict[str, float | str]], panel: Panel
) -> list[dict[str, float | str]]:
    """Placements for every good board, each tagged with its ``board`` label."""
    result: list[dict[str, float | str]] = []
    for column, row in panel.boards():
        dx = column * panel.pitch_x_mm
        dy = row * panel.pitch_y_mm
        for step in steps:
            new = dict(step)
            new["target_x"] = float(step["target_x"]) + dx
            new["target_y"] = float(step["target_y"]) + dy
            new["board"] = f"{column + 1},{row + 1}"
            result.append(new)
    return result


def board_labels(steps: Iterable[dict[str, float | str]]) -> list[str]:
    """Distinct board labels in order."""
    seen: list[str] = []
    for step in steps:
        label = str(step.get("board", ""))
        if label and label not in seen:
            seen.append(label)
    return seen
