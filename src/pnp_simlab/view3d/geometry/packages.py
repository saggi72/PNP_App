"""SMD packages: chip resistors/capacitors and IC bodies."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, cast

import pyvista as pv

# Body size (x, y, z) in mm per package kind.
# mặc định — sửa trong layout khi cần đúng package thật.
PACKAGE_SIZES_MM: dict[str, tuple[float, float, float]] = {
    "0201": (0.6, 0.3, 0.3),
    "0402": (1.0, 0.5, 0.5),
    "0603": (1.6, 0.8, 0.8),
    "0805": (2.0, 1.25, 1.0),
    "1206": (3.2, 1.6, 1.1),
    "SOT-23": (2.9, 1.3, 1.0),
    "SOIC": (4.9, 3.9, 1.5),
    "QFN": (5.0, 5.0, 0.9),
    "QFP": (10.0, 10.0, 1.4),
    "BGA": (15.0, 15.0, 1.7),
}

CHIP_KINDS = {"0201", "0402", "0603", "0805", "1206"}

PackageKind = Literal[
    "0201", "0402", "0603", "0805", "1206", "SOT-23", "SOIC", "QFN", "QFP", "BGA"
]


def package_kind_for(part_code: str) -> str:
    """Map a part code such as ``R0603`` to a package kind such as ``0603``."""
    for kind in PACKAGE_SIZES_MM:
        if part_code.endswith(kind):
            return kind
    return "0603"


@dataclass(frozen=True)
class PackageParams:
    """One SMD package."""

    kind: PackageKind = "0603"
    size_mm: tuple[float, float, float] | None = None
    # mặc định — sửa trong layout khi cần đúng package thật
    terminal_length_mm: float = 0.15


def package_body(params: PackageParams) -> pv.PolyData:
    """Package body with two nickel terminals for chip packages.

    Local origin: centre of the bottom face (z = 0). The package is centred on
    X and Y and extends up to its height.
    """
    width, depth, height = params.size_mm or PACKAGE_SIZES_MM[params.kind]
    if params.kind not in CHIP_KINDS:
        return pv.Box(bounds=(-width / 2.0, width / 2.0, -depth / 2.0, depth / 2.0, 0.0, height))
    terminal = min(params.terminal_length_mm, width / 4.0)
    body = pv.Box(
        bounds=(
            -width / 2.0 + terminal,
            width / 2.0 - terminal,
            -depth / 2.0,
            depth / 2.0,
            0.0,
            height,
        )
    )
    left = pv.Box(
        bounds=(-width / 2.0, -width / 2.0 + terminal, -depth / 2.0, depth / 2.0, 0.0, height)
    )
    right = pv.Box(
        bounds=(width / 2.0 - terminal, width / 2.0, -depth / 2.0, depth / 2.0, 0.0, height)
    )
    return cast(pv.PolyData, body.merge([left, right]))
