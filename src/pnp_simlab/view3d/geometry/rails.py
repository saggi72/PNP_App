"""Linear rails and carriage blocks."""
from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import pyvista as pv


@dataclass(frozen=True)
class LinearRailParams:
    """A profiled linear rail along +X."""

    length_mm: float = 200.0
    width_mm: float = 15.0
    height_mm: float = 12.0
    # mặc định — sửa trong layout khi cần đúng series thật
    ridge_width_mm: float = 6.0


@dataclass(frozen=True)
class CarriageBlockParams:
    """A rail carriage block along +X."""

    length_mm: float = 40.0
    width_mm: float = 24.0
    height_mm: float = 14.0


def linear_rail(params: LinearRailParams) -> pv.PolyData:
    """Rail base plus a raised ridge.

    Local origin: centre of the start face on the mounting surface (x = 0,
    z = 0). The rail extends to x = ``length_mm`` and up to z = ``height_mm``.
    """
    base_height = params.height_mm * 0.6
    base = pv.Box(
        bounds=(
            0.0,
            params.length_mm,
            -params.width_mm / 2.0,
            params.width_mm / 2.0,
            0.0,
            base_height,
        )
    )
    ridge = pv.Box(
        bounds=(
            0.0,
            params.length_mm,
            -params.ridge_width_mm / 2.0,
            params.ridge_width_mm / 2.0,
            base_height,
            params.height_mm,
        )
    )
    return cast(pv.PolyData, base.merge(ridge))


def carriage_block(params: CarriageBlockParams) -> pv.PolyData:
    """Carriage block box.

    Local origin: centre of the bottom start face (x = 0, z = 0). The block
    extends to x = ``length_mm`` and up to z = ``height_mm``.
    """
    return pv.Box(
        bounds=(
            0.0,
            params.length_mm,
            -params.width_mm / 2.0,
            params.width_mm / 2.0,
            0.0,
            params.height_mm,
        )
    )
