"""Miscellaneous machine parts: nozzle changer, reject box, pump, cover, E-STOP."""
from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import pyvista as pv


@dataclass(frozen=True)
class NozzleChangerParams:
    """The nozzle changer station."""

    width_mm: float = 80.0
    depth_mm: float = 40.0
    height_mm: float = 30.0
    slots: int = 4
    # mặc định — sửa trong layout khi cần đúng trạm thật
    post_height_mm: float = 6.0


@dataclass(frozen=True)
class RejectBoxParams:
    """The reject bin."""

    width_mm: float = 60.0
    depth_mm: float = 60.0
    height_mm: float = 40.0


@dataclass(frozen=True)
class PumpParams:
    """The vacuum pump body."""

    width_mm: float = 120.0
    depth_mm: float = 80.0
    height_mm: float = 100.0


@dataclass(frozen=True)
class CoverParams:
    """The machine cover shell."""

    width_mm: float = 600.0
    depth_mm: float = 500.0
    height_mm: float = 400.0
    thickness_mm: float = 4.0


@dataclass(frozen=True)
class EStopParams:
    """The E-STOP button."""

    diameter_mm: float = 40.0
    height_mm: float = 30.0


def nozzle_changer(params: NozzleChangerParams) -> pv.PolyData:
    """Changer base with one raised post per slot.

    Local origin: centre of the bottom face (z = 0). The base extends up to
    z = ``height_mm``; posts add ``post_height_mm`` on top.
    """
    base = pv.Box(
        bounds=(
            -params.width_mm / 2.0,
            params.width_mm / 2.0,
            -params.depth_mm / 2.0,
            params.depth_mm / 2.0,
            0.0,
            params.height_mm,
        )
    )
    posts = []
    slot_width = params.width_mm / (params.slots + 1)
    for index in range(params.slots):
        x = -params.width_mm / 2.0 + slot_width * (index + 1)
        posts.append(
            pv.Box(
                bounds=(
                    x - 4.0,
                    x + 4.0,
                    -8.0,
                    8.0,
                    params.height_mm,
                    params.height_mm + params.post_height_mm,
                )
            )
        )
    return base.merge(posts) if posts else base


def reject_box(params: RejectBoxParams) -> pv.PolyData:
    """Reject bin box.

    Local origin: centre of the bottom face (z = 0). The bin extends up to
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


def vacuum_pump(params: PumpParams) -> pv.PolyData:
    """Vacuum pump body box.

    Local origin: centre of the bottom face (z = 0). The pump extends up to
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


def cover_shell(params: CoverParams) -> pv.PolyData:
    """Cover shell: four side walls plus a top panel.

    Local origin: centre of the bottom face (z = 0). The shell extends up to
    z = ``height_mm``; walls are ``thickness_mm`` thick.
    """
    half_w = params.width_mm / 2.0
    half_d = params.depth_mm / 2.0
    t = params.thickness_mm
    walls = [
        pv.Box(bounds=(-half_w, -half_w + t, -half_d, half_d, 0.0, params.height_mm)),
        pv.Box(bounds=(half_w - t, half_w, -half_d, half_d, 0.0, params.height_mm)),
        pv.Box(bounds=(-half_w, half_w, -half_d, -half_d + t, 0.0, params.height_mm)),
        pv.Box(bounds=(-half_w, half_w, half_d - t, half_d, 0.0, params.height_mm)),
        pv.Box(
            bounds=(-half_w, half_w, -half_d, half_d, params.height_mm - t, params.height_mm)
        ),
    ]
    return cast(pv.PolyData, walls[0].merge(walls[1:]))


def estop_button(params: EStopParams) -> pv.PolyData:
    """E-STOP base plus red button head.

    Local origin: centre of the bottom face (z = 0). The button extends up to
    z = ``height_mm``.
    """
    base_height = params.height_mm * 0.6
    base = pv.Cylinder(
        center=(0.0, 0.0, base_height / 2.0),
        direction=(0.0, 0.0, 1.0),
        radius=params.diameter_mm / 2.0,
        height=base_height,
        resolution=32,
        capping=True,
    )
    head = pv.Cylinder(
        center=(0.0, 0.0, base_height + (params.height_mm - base_height) / 2.0),
        direction=(0.0, 0.0, 1.0),
        radius=params.diameter_mm / 2.0 * 0.6,
        height=params.height_mm - base_height,
        resolution=32,
        capping=True,
    )
    return cast(pv.PolyData, base.merge(head))
