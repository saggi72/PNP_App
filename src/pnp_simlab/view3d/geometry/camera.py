"""Cameras: body, lens and optional ring light."""
from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import numpy as np
import pyvista as pv


@dataclass(frozen=True)
class CameraParams:
    """One machine camera."""

    body_width_mm: float = 30.0
    body_height_mm: float = 30.0
    body_depth_mm: float = 25.0
    lens_diameter_mm: float = 16.0
    lens_length_mm: float = 12.0
    ring_light: bool = True
    # mặc định — sửa trong layout khi cần đúng camera thật
    ring_light_minor_mm: float = 1.0


def _annulus(inner_radius: float, outer_radius: float, height: float, resolution: int = 32) -> pv.PolyData:
    """Closed flat ring (washer) along +Z from z = 0 to z = ``height``."""
    angles = np.linspace(0.0, 2.0 * np.pi, resolution, endpoint=False)
    cos, sin = np.cos(angles), np.sin(angles)
    rings = []
    for z, radius in (
        (0.0, outer_radius),
        (height, outer_radius),
        (0.0, inner_radius),
        (height, inner_radius),
    ):
        rings.append(np.column_stack([radius * cos, radius * sin, np.full(resolution, z)]))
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


def camera_module(params: CameraParams) -> pv.PolyData:
    """Camera body, lens and ring light, looking down.

    Local origin: centre of the lens front face (z = 0). The body extends up
    to z = ``body_depth_mm``; the lens extends down to z = -``lens_length_mm``.
    """
    body = pv.Box(
        bounds=(
            -params.body_width_mm / 2.0,
            params.body_width_mm / 2.0,
            -params.body_height_mm / 2.0,
            params.body_height_mm / 2.0,
            0.0,
            params.body_depth_mm,
        )
    )
    lens = pv.Cylinder(
        center=(0.0, 0.0, -params.lens_length_mm / 2.0),
        direction=(0.0, 0.0, 1.0),
        radius=params.lens_diameter_mm / 2.0,
        height=params.lens_length_mm,
        resolution=24,
        capping=True,
    )
    mesh = cast(pv.PolyData, body.merge(lens))
    if params.ring_light:
        ring_radius = params.lens_diameter_mm / 2.0 + 2.0
        ring = _annulus(
            ring_radius - params.ring_light_minor_mm,
            ring_radius + params.ring_light_minor_mm,
            params.ring_light_minor_mm * 2.0,
        )
        ring.points[:, 2] -= params.lens_length_mm / 2.0 + params.ring_light_minor_mm
        mesh = cast(pv.PolyData, mesh.merge(ring))
    return mesh
