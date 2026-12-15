"""IC trays."""
from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import pyvista as pv


@dataclass(frozen=True)
class TrayParams:
    """An IC tray with a pocket grid."""

    width_mm: float = 150.0
    depth_mm: float = 100.0
    height_mm: float = 12.0
    rows: int = 4
    cols: int = 6
    pocket_size_mm: float = 12.0


def pocket_centers(params: TrayParams) -> list[tuple[float, float]]:
    """(x, y) centres of the tray pockets."""
    centers: list[tuple[float, float]] = []
    step_x = params.width_mm / params.cols
    step_y = params.depth_mm / params.rows
    for row in range(params.rows):
        for col in range(params.cols):
            x = -params.width_mm / 2.0 + step_x * (col + 0.5)
            y = -params.depth_mm / 2.0 + step_y * (row + 0.5)
            centers.append((x, y))
    return centers


def ic_tray(params: TrayParams) -> pv.PolyData:
    """Tray base with one pocket opening per grid cell.

    Local origin: centre of the bottom face (z = 0). The tray extends up to
    z = ``height_mm``.
    """
    base = pv.Box(
        bounds=(
            -params.width_mm / 2.0,
            params.width_mm / 2.0,
            -params.depth_mm / 2.0,
            params.depth_mm / 2.0,
            0.0,
            params.height_mm,
        )
    )
    pockets = []
    half = params.pocket_size_mm / 2.0
    for x, y in pocket_centers(params):
        pockets.append(
            pv.Box(
                bounds=(
                    x - half,
                    x + half,
                    y - half,
                    y + half,
                    params.height_mm - 0.01,
                    params.height_mm,
                )
            )
        )
    return cast(pv.PolyData, base.merge(pockets))
