"""Tape feeders, reels and strip feeders."""
from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import numpy as np
import pyvista as pv

# Standard tape widths and pocket pitches (mm).
TAPE_WIDTHS_MM = (8.0, 12.0, 16.0, 24.0)
TAPE_PITCHES_MM = (1.0, 2.0, 4.0, 8.0)

# mặc định — sửa trong layout khi cần đúng feeder thật.
POCKET_START_MM = 10.0
POCKET_END_MARGIN_MM = 5.0


@dataclass(frozen=True)
class TapeFeederParams:
    """An electric tape feeder."""

    width_mm: float = 8.0
    length_mm: float = 120.0
    height_mm: float = 40.0
    pitch_mm: float = 4.0
    pocket_count: int = 20


@dataclass(frozen=True)
class ReelParams:
    """A 7 inch component reel."""

    diameter_mm: float = 177.8
    width_mm: float = 8.0
    hub_diameter_mm: float = 60.0


@dataclass(frozen=True)
class StripFeederParams:
    """A strip feeder."""

    width_mm: float = 30.0
    length_mm: float = 150.0
    height_mm: float = 20.0


def pocket_centers(params: TapeFeederParams) -> list[float]:
    """X centres of the tape pockets, spaced exactly ``pitch_mm`` apart."""
    centers: list[float] = []
    x = POCKET_START_MM
    while x <= params.length_mm - POCKET_END_MARGIN_MM and len(centers) < params.pocket_count:
        centers.append(x)
        x += params.pitch_mm
    return centers


def tape_feeder(params: TapeFeederParams) -> pv.PolyData:
    """Feeder body with a tape strip and pocket openings.

    Local origin: centre of the bottom start face (x = 0, z = 0). The body
    extends to x = ``length_mm`` and up to z = ``height_mm``.
    """
    body = pv.Box(
        bounds=(
            0.0,
            params.length_mm,
            -params.width_mm / 2.0,
            params.width_mm / 2.0,
            0.0,
            params.height_mm,
        )
    )
    tape_top = params.height_mm - 0.01
    tape = pv.Box(
        bounds=(
            0.0,
            params.length_mm,
            -params.width_mm * 0.4,
            params.width_mm * 0.4,
            tape_top - 1.0,
            tape_top,
        )
    )
    pockets = []
    for x in pocket_centers(params):
        pockets.append(
            pv.Box(
                bounds=(
                    x - params.pitch_mm * 0.3,
                    x + params.pitch_mm * 0.3,
                    -params.width_mm * 0.25,
                    params.width_mm * 0.25,
                    tape_top,
                    params.height_mm,
                )
            )
        )
    return cast(pv.PolyData, body.merge([tape, *pockets]))


def _ring_y(inner_radius: float, outer_radius: float, width: float, resolution: int = 48) -> pv.PolyData:
    """Closed ring (washer) with its axis along Y, centred on the origin."""
    angles = np.linspace(0.0, 2.0 * np.pi, resolution, endpoint=False)
    cos, sin = np.cos(angles), np.sin(angles)
    rings = []
    for y, radius in (
        (-width / 2.0, outer_radius),
        (width / 2.0, outer_radius),
        (-width / 2.0, inner_radius),
        (width / 2.0, inner_radius),
    ):
        rings.append(np.column_stack([radius * cos, np.full(resolution, y), radius * sin]))
    points = np.vstack(rings)
    outer_start, outer_end, inner_start, inner_end = (
        np.arange(resolution) + index * resolution for index in range(4)
    )
    faces: list[int] = []
    for i in range(resolution):
        j = (i + 1) % resolution
        faces.extend([4, outer_start[i], outer_start[j], outer_end[j], outer_end[i]])
        faces.extend([4, inner_start[i], inner_end[i], inner_end[j], inner_start[j]])
        faces.extend([4, outer_start[i], inner_start[i], inner_start[j], outer_start[j]])
        faces.extend([4, outer_end[i], outer_end[j], inner_end[j], inner_end[i]])
    return pv.PolyData(points, np.array(faces))


def reel(params: ReelParams) -> pv.PolyData:
    """Component reel with a hub hole.

    Local origin: centre of the reel. The reel axis is the Y axis; the outer
    diameter lies in the XZ plane.
    """
    return _ring_y(params.hub_diameter_mm / 2.0, params.diameter_mm / 2.0, params.width_mm)


def strip_feeder(params: StripFeederParams) -> pv.PolyData:
    """Strip feeder box.

    Local origin: centre of the bottom start face (x = 0, z = 0). The feeder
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


def feeder_label(text: str, height_mm: float = 6.0) -> pv.PolyData:
    """Flat 3D text label lying on the XY plane, facing +Z.

    Local origin: centre of the text. Used at the highest level of detail to
    print the feeder id on top of the tape.
    """
    label = pv.Text3D(text, height=height_mm)
    label.translate((-label.center[0], -label.center[1], 0.0), inplace=True)
    return label
