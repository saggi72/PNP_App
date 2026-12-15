"""Aluminium extrusion bars (2020 / 3030 / 4040) with simplified T-slots."""
from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import numpy as np
import pyvista as pv

# ASSUMPTION: slot width and depth are fractions of the profile side when not
# given; real profiles use 6 mm / 8 mm slots but the fractions keep the shape
# recognisable for every series.
SLOT_WIDTH_FRACTION = 0.35
SLOT_DEPTH_FRACTION = 0.15


@dataclass(frozen=True)
class ExtrusionParams:
    """One extrusion bar.

    ``width_mm`` is the square profile side (20 for 2020, 30 for 3030, 40 for
    4040). Slot sizes default to fractions of the side — mặc định, sửa trong
    layout khi cần đúng series thật.
    """

    width_mm: float = 20.0
    length_mm: float = 100.0
    slot_width_mm: float | None = None
    slot_depth_mm: float | None = None


def _cross_section(width: float, slot_w: float, slot_d: float) -> list[tuple[float, float]]:
    """Closed (y, z) polygon of a square profile with four T-slot notches."""
    half = width / 2.0
    sw = slot_w / 2.0
    inner = half - slot_d
    return [
        (-half, -half),
        (-sw, -half),
        (-sw, -inner),
        (sw, -inner),
        (sw, -half),
        (half, -half),
        (half, -sw),
        (inner, -sw),
        (inner, sw),
        (half, sw),
        (half, half),
        (sw, half),
        (sw, inner),
        (-sw, inner),
        (-sw, half),
        (-half, half),
        (-half, sw),
        (-inner, sw),
        (-inner, -sw),
        (-half, -sw),
    ]


def extrusion_bar(params: ExtrusionParams) -> pv.PolyData:
    """Extrusion bar along +X.

    Local origin: centre of the start face (x = 0). The bar extends to
    x = ``length_mm``; the profile is centred on the Y and Z axes.
    """
    width = params.width_mm
    slot_w = params.slot_width_mm if params.slot_width_mm is not None else width * SLOT_WIDTH_FRACTION
    slot_d = params.slot_depth_mm if params.slot_depth_mm is not None else width * SLOT_DEPTH_FRACTION
    section = _cross_section(width, slot_w, slot_d)
    points = np.array([(0.0, y, z) for y, z in section])
    faces = np.array([len(points), *range(len(points))])
    polygon = pv.PolyData(points, faces)
    return cast(pv.PolyData, polygon.extrude((params.length_mm, 0.0, 0.0), capping=True))
