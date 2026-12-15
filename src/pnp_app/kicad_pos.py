"""Import component positions from KiCad ``.pos`` (ASCII or CSV) files.

ASCII (``Ref Val Package PosX PosY Rot Side``)::

    ### Module positions - created on ...
    ## Unit = mm, Angle = deg.
    # Ref     Val       Package                PosX       PosY       Rot  Side
    C1        100n      C_0603_1608Metric     10.0000    -5.0000   90.0000  top

CSV (``Ref,Val,Package,PosX,PosY,Rot,Side``) as written by "Generate Placement Files".
Footprints map to library packages with :data:`DEFAULT_FOOTPRINT_MAP` plus a
user map; unknown footprints keep their name so the library check flags them.
"""
from __future__ import annotations

import csv
import io
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

DEFAULT_FOOTPRINT_MAP: dict[str, str] = {
    r"_0201_": "0201",
    r"_0402_": "0402",
    r"_0603_": "0603",
    r"_0805_": "0805",
    r"_1206_": "1206",
    r"SOT-23": "SOT-23",
    r"SOIC-8": "SOIC-8",
    r"QFP-32|LQFP-32|TQFP-32": "QFP-32",
}

INCH_TO_MM = 25.4


@dataclass(frozen=True)
class PosEntry:
    """One component from the .pos file (mm, degrees)."""

    ref: str
    value: str
    footprint: str
    x_mm: float
    y_mm: float
    rotation_deg: float
    side: str


def map_footprint(footprint: str, user_map: Mapping[str, str] | None = None) -> str:
    """Library package for a KiCad footprint (user map first, then defaults)."""
    if user_map and footprint in user_map:
        return user_map[footprint]
    for pattern, package in DEFAULT_FOOTPRINT_MAP.items():
        if re.search(pattern, footprint, re.IGNORECASE):
            return package
    return footprint


def _number(text: str) -> float:
    return float(text.strip())


MAX_PLACEMENT_FILE_BYTES = 20 * 1024 * 1024


def read_placement_text(path: Path) -> str:
    """Text of a user-chosen .pos/.csv file; refuses folders and files over 20 MB."""
    if not path.is_file():
        raise ValueError(f"Không phải tệp: {path}")
    if path.stat().st_size > MAX_PLACEMENT_FILE_BYTES:
        raise ValueError(f"Tệp quá lớn (> 20 MB): {path.name}")
    return path.read_text(encoding="utf-8-sig", errors="replace")


def parse_pos(text: str) -> list[PosEntry]:
    """Parse a KiCad .pos file (ASCII or CSV); malformed rows are skipped."""
    scale = 1.0
    entries: list[PosEntry] = []
    stripped = text.lstrip("﻿")
    first = next((line for line in stripped.splitlines() if line.strip()), "")
    if first.startswith(("Ref,", '"Ref"')):
        for row in csv.DictReader(io.StringIO(stripped)):
            try:
                entries.append(
                    PosEntry(
                        row["Ref"].strip(),
                        row.get("Val", "").strip(),
                        row["Package"].strip(),
                        _number(row["PosX"]),
                        _number(row["PosY"]),
                        _number(row["Rot"]),
                        row.get("Side", "top").strip().lower(),
                    )
                )
            except (KeyError, ValueError, AttributeError):
                continue
        return entries
    for line in stripped.splitlines():
        if line.startswith("#"):
            if "unit = in" in line.lower():
                scale = INCH_TO_MM
            continue
        parts = line.split()
        if len(parts) < 7:
            continue
        try:
            x, y, rot = _number(parts[-4]), _number(parts[-3]), _number(parts[-2])
        except ValueError:
            continue
        entries.append(
            PosEntry(
                parts[0],
                parts[1],
                " ".join(parts[2:-4]),
                x * scale,
                y * scale,
                rot,
                parts[-1].lower(),
            )
        )
    return entries


def to_rows(
    entries: list[PosEntry],
    side: str = "top",
    user_map: Mapping[str, str] | None = None,
    feeder_for: Mapping[str, str] | None = None,
) -> list[tuple[str, str, str, float, float, float]]:
    """Job rows ``(part, feeder, package, x, y, rotation)`` for one board side.

    KiCad's Y axis points up like the machine's, so values are used as is;
    the part code is the value (``100n``), the feeder comes from ``feeder_for``
    keyed by package (empty when unknown, to be filled in on the Job page).
    """
    rows = []
    for entry in entries:
        if side and entry.side != side:
            continue
        package = map_footprint(entry.footprint, user_map)
        feeder = (feeder_for or {}).get(package, "")
        rows.append(
            (entry.value or entry.ref, feeder, package, entry.x_mm, entry.y_mm, entry.rotation_deg)
        )
    return rows
