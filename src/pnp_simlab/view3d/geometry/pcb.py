"""PCB boards: FR4 body, fiducials and pads."""
from __future__ import annotations

from dataclasses import dataclass

import pyvista as pv

# mặc định — sửa trong layout khi cần đúng board thật.
FIDUCIAL_DIAMETER_MM = 1.0
SURFACE_FEATURE_HEIGHT_MM = 0.01


@dataclass(frozen=True)
class PcbParams:
    """One PCB."""

    width_mm: float = 100.0
    depth_mm: float = 80.0
    thickness_mm: float = 1.6
    fiducials: tuple[tuple[float, float], ...] = ()
    pads: tuple[tuple[float, float, float, float], ...] = ()


def pcb_board(params: PcbParams) -> pv.PolyData:
    """FR4 board with copper fiducials and pads on the top face.

    Local origin: centre of the bottom face (z = 0). The board is centred on
    X and Y and extends up to z = ``thickness_mm``; surface features add
    ``SURFACE_FEATURE_HEIGHT_MM`` on top.
    """
    board = pv.Box(
        bounds=(
            -params.width_mm / 2.0,
            params.width_mm / 2.0,
            -params.depth_mm / 2.0,
            params.depth_mm / 2.0,
            0.0,
            params.thickness_mm,
        )
    )
    features = []
    for x, y in params.fiducials:
        features.append(
            pv.Cylinder(
                center=(x, y, params.thickness_mm + SURFACE_FEATURE_HEIGHT_MM / 2.0),
                direction=(0.0, 0.0, 1.0),
                radius=FIDUCIAL_DIAMETER_MM / 2.0,
                height=SURFACE_FEATURE_HEIGHT_MM,
                resolution=16,
                capping=True,
            )
        )
    for x, y, pad_w, pad_d in params.pads:
        features.append(
            pv.Box(
                bounds=(
                    x - pad_w / 2.0,
                    x + pad_w / 2.0,
                    y - pad_d / 2.0,
                    y + pad_d / 2.0,
                    params.thickness_mm,
                    params.thickness_mm + SURFACE_FEATURE_HEIGHT_MM,
                )
            )
        )
    return board.merge(features) if features else board
