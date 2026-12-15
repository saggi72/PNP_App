"""Ball screws: shaft, nut, bearing block and coupling."""
from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import numpy as np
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


# mặc định — sửa khi cần đúng ren thật.
THREAD_PITCH_MM = 5.0
THREAD_DEPTH_MM = 1.0
THREAD_POINTS_PER_TURN = 16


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


def threaded_shaft(params: BallscrewParams) -> pv.PolyData:
    """Screw shaft with a helical thread (detail level of the 3D view).

    Local origin: centre of the start face (x = 0). The shaft extends to
    x = ``length_mm`` along the X axis; the thread is a tube wound around the
    shaft surface with ``THREAD_PITCH_MM`` between turns.
    """
    shaft = ballscrew_shaft(params)
    turns = params.length_mm / THREAD_PITCH_MM
    count = max(int(turns * THREAD_POINTS_PER_TURN), 2)
    t = np.linspace(0.0, params.length_mm, count)
    angle = 2.0 * np.pi * t / THREAD_PITCH_MM
    radius = params.diameter_mm / 2.0
    points = np.column_stack([t, radius * np.cos(angle), radius * np.sin(angle)])
    thread = pv.lines_from_points(points).tube(
        radius=THREAD_DEPTH_MM / 2.0, n_sides=6
    )
    return cast(pv.PolyData, shaft.merge(thread))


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
