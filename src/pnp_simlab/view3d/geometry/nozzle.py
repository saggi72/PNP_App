"""Juki 500 series nozzles: body cylinder plus tip cone."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, cast

import pyvista as pv

# Tip diameters per Juki 500 series type (mm).
# mặc định — sửa trong layout khi cần đúng nozzle thật.
JUKI_TIP_DIAMETER_MM = {"501": 0.4, "502": 0.5, "503": 0.7, "504": 1.0, "505": 1.5}


@dataclass(frozen=True)
class NozzleParams:
    """One Juki style nozzle tip."""

    tip_type: Literal["501", "502", "503", "504", "505"] = "502"
    diameter_mm: float | None = None
    length_mm: float = 20.0
    body_diameter_mm: float | None = None


def nozzle_tip(params: NozzleParams) -> pv.PolyData:
    """Nozzle body plus tip cone, pointing down.

    Local origin: centre of the mounting (top) face (z = 0). The nozzle
    extends down to z = -``length_mm``; the tip cone ends at the tip diameter.
    """
    tip_diameter = (
        params.diameter_mm
        if params.diameter_mm is not None
        else JUKI_TIP_DIAMETER_MM[params.tip_type]
    )
    body_diameter = (
        params.body_diameter_mm
        if params.body_diameter_mm is not None
        else max(tip_diameter * 3.0, 3.0)
    )
    body_length = params.length_mm * 0.7
    tip_length = params.length_mm - body_length
    body = pv.Cylinder(
        center=(0.0, 0.0, -body_length / 2.0),
        direction=(0.0, 0.0, 1.0),
        radius=body_diameter / 2.0,
        height=body_length,
        resolution=24,
        capping=True,
    )
    tip = pv.Cone(
        center=(0.0, 0.0, -body_length - tip_length / 2.0),
        direction=(0.0, 0.0, -1.0),
        height=tip_length,
        radius=tip_diameter / 2.0,
        resolution=24,
        capping=True,
    )
    return cast(pv.PolyData, body.merge(tip))
