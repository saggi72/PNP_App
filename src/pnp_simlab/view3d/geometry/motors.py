"""Stepper motors: NEMA 8 / 11 / 17 / 23 with solid or hollow shafts."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, cast

import numpy as np
import pyvista as pv

# Face sizes and default body lengths per NEMA frame (mm).
# mặc định — sửa trong layout khi cần đúng model thật.
NEMA_FACE_MM = {"NEMA8": 20.3, "NEMA11": 28.2, "NEMA17": 42.3, "NEMA23": 56.4}
NEMA_BODY_MM = {"NEMA8": 28.0, "NEMA11": 32.0, "NEMA17": 40.0, "NEMA23": 56.0}
NEMA_SHAFT_DIAMETER_MM = {"NEMA8": 4.0, "NEMA11": 5.0, "NEMA17": 5.0, "NEMA23": 6.35}


@dataclass(frozen=True)
class MotorParams:
    """One stepper motor.

    ``frame`` selects the NEMA face size; ``shaft`` is ``"solid"`` or
    ``"hollow"`` (hollow shafts drive the nozzle rotation directly).
    """

    frame: Literal["NEMA8", "NEMA11", "NEMA17", "NEMA23"] = "NEMA17"
    shaft: Literal["solid", "hollow"] = "solid"
    body_length_mm: float | None = None
    shaft_length_mm: float = 15.0
    shaft_diameter_mm: float | None = None


def _tube(inner_radius: float, outer_radius: float, length: float, resolution: int = 32) -> pv.PolyData:
    """Closed tube along +X from x = 0 to x = ``length``."""
    angles = np.linspace(0.0, 2.0 * np.pi, resolution, endpoint=False)
    cos, sin = np.cos(angles), np.sin(angles)
    rings = []
    for x, radius in (
        (0.0, outer_radius),
        (length, outer_radius),
        (0.0, inner_radius),
        (length, inner_radius),
    ):
        rings.append(np.column_stack([np.full(resolution, x), radius * cos, radius * sin]))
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


def stepper_motor(params: MotorParams) -> pv.PolyData:
    """Motor body plus shaft.

    Local origin: centre of the mounting (front) face. The body extends along
    +X to x = body length; the shaft extends along -X to x = -shaft length.
    """
    face = NEMA_FACE_MM[params.frame]
    body_length = (
        params.body_length_mm if params.body_length_mm is not None else NEMA_BODY_MM[params.frame]
    )
    shaft_diameter = (
        params.shaft_diameter_mm
        if params.shaft_diameter_mm is not None
        else NEMA_SHAFT_DIAMETER_MM[params.frame]
    )
    body = pv.Box(
        bounds=(0.0, body_length, -face / 2.0, face / 2.0, -face / 2.0, face / 2.0)
    )
    if params.shaft == "hollow":
        shaft = _tube(shaft_diameter / 2.0 * 0.55, shaft_diameter / 2.0, params.shaft_length_mm)
        shaft.translate((0.0, 0.0, 0.0), inplace=True)
        shaft.points[:, 0] -= params.shaft_length_mm
    else:
        shaft = pv.Cylinder(
            center=(-params.shaft_length_mm / 2.0, 0.0, 0.0),
            direction=(1.0, 0.0, 0.0),
            radius=shaft_diameter / 2.0,
            height=params.shaft_length_mm,
            resolution=24,
            capping=True,
        )
    return cast(pv.PolyData, body.merge(shaft))
