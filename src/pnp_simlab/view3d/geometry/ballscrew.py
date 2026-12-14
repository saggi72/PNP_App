"""Ball screws: shaft, nut, bearing block and coupling."""
from __future__ import annotations

from dataclasses import dataclass

import pyvista as pv


@dataclass(frozen=True)
class BallscrewParams:
    """A ball screw shaft along +X."""

    length_mm: float = 300.0
    diameter_mm: float = 12.0
    # mặc định — sửa trong layout khi cần đúng series thật
    resolution: int = 32


@dataclass(frozen=True)
class NutParams:
    """A ball screw nut along +X."""

    length_mm: float = 30.0
    diameter_mm: float = 24.0


@dataclass(frozen=True)
class BearingBlockParams:
    """A screw end bearing block."""

    width_mm: float = 40.0
    height_mm: float = 30.0
    depth_mm: float = 20.0


@dataclass(frozen=True)
class CouplingParams:
    """A motor-to-screw coupling along +X."""

    length_mm: float = 25.0
    diameter_mm: float = 16.0


def ballscrew_shaft(params: BallscrewParams) -> pv.PolyData:
    """Cylindrical screw shaft (thread simplified to the plain shaft).

    Local origin: centre of the start face (x = 0). The shaft extends to
    x = ``length_mm`` along the X axis.
    """
    return pv.Cylinder(
        center=(params.length_mm / 2.0, 0.0, 0.0),
        direction=(1.0, 0.0, 0.0),
        radius=params.diameter_mm / 2.0,
        height=params.length_mm,
        resolution=params.resolution,
        capping=True,
    )


def ballscrew_nut(params: NutParams) -> pv.PolyData:
    """Nut cylinder around the screw.

    Local origin: centre of the start face (x = 0). The nut extends to
    x = ``length_mm`` along the X axis.
    """
    return pv.Cylinder(
        center=(params.length_mm / 2.0, 0.0, 0.0),
        direction=(1.0, 0.0, 0.0),
        radius=params.diameter_mm / 2.0,
        height=params.length_mm,
        resolution=32,
        capping=True,
    )


def bearing_block(params: BearingBlockParams) -> pv.PolyData:
    """Bearing block box.

    Local origin: centre of the bottom face (z = 0). The block is centred on
    the Y axis and extends from x = 0 to x = ``depth_mm``.
    """
    return pv.Box(
        bounds=(
            0.0,
            params.depth_mm,
            -params.width_mm / 2.0,
            params.width_mm / 2.0,
            0.0,
            params.height_mm,
        )
    )


def coupling(params: CouplingParams) -> pv.PolyData:
    """Coupling cylinder.

    Local origin: centre of the start face (x = 0). The coupling extends to
    x = ``length_mm`` along the X axis.
    """
    return pv.Cylinder(
        center=(params.length_mm / 2.0, 0.0, 0.0),
        direction=(1.0, 0.0, 0.0),
        radius=params.diameter_mm / 2.0,
        height=params.length_mm,
        resolution=24,
        capping=True,
    )
