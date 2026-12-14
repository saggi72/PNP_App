"""Pick head: plate, Z axis block and nozzle holder."""
from __future__ import annotations

from dataclasses import dataclass

import pyvista as pv


@dataclass(frozen=True)
class HeadPlateParams:
    """The head mounting plate."""

    width_mm: float = 120.0
    depth_mm: float = 60.0
    thickness_mm: float = 8.0


@dataclass(frozen=True)
class ZAxisParams:
    """One Z axis block of the head."""

    width_mm: float = 30.0
    depth_mm: float = 25.0
    travel_mm: float = 30.0


@dataclass(frozen=True)
class NozzleHolderParams:
    """The bracket that holds one nozzle."""

    width_mm: float = 20.0
    depth_mm: float = 20.0
    height_mm: float = 15.0


def head_plate(params: HeadPlateParams) -> pv.PolyData:
    """Head plate box.

    Local origin: centre of the bottom face (z = 0). The plate is centred on
    X and Y and extends up to z = ``thickness_mm``.
    """
    return pv.Box(
        bounds=(
            -params.width_mm / 2.0,
            params.width_mm / 2.0,
            -params.depth_mm / 2.0,
            params.depth_mm / 2.0,
            0.0,
            params.thickness_mm,
        )
    )


def z_axis_block(params: ZAxisParams) -> pv.PolyData:
    """Z axis carriage block.

    Local origin: centre of the top face (z = 0). The block extends down to
    z = -``travel_mm``.
    """
    return pv.Box(
        bounds=(
            -params.width_mm / 2.0,
            params.width_mm / 2.0,
            -params.depth_mm / 2.0,
            params.depth_mm / 2.0,
            -params.travel_mm,
            0.0,
        )
    )


def nozzle_holder(params: NozzleHolderParams) -> pv.PolyData:
    """Nozzle holder bracket.

    Local origin: centre of the bottom face (z = 0). The bracket extends up to
    z = ``height_mm``.
    """
    return pv.Box(
        bounds=(
            -params.width_mm / 2.0,
            params.width_mm / 2.0,
            -params.depth_mm / 2.0,
            params.depth_mm / 2.0,
            0.0,
            params.height_mm,
        )
    )
