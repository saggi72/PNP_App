"""Pure-logic tests: fiducial alignment, panelization and KiCad .pos import."""
from __future__ import annotations

import math
from pathlib import Path

import pytest

from pnp_app.alignment import BoardTransform, apply_to_steps, fit_transform
from pnp_app.kicad_pos import map_footprint, parse_pos, to_rows
from pnp_app.panelize import Panel, board_labels, panelize, parse_skip

DESIGN = [(0.0, 0.0), (100.0, 0.0), (100.0, 60.0)]


def _measure(transform: BoardTransform) -> list[tuple[float, float]]:
    return [transform.apply(x, y) for x, y in DESIGN]


def test_single_fiducial_is_translation() -> None:
    result = fit_transform([(10.0, 5.0)], [(12.0, 4.0)])
    assert result.transform.tx == pytest.approx(2.0)
    assert result.transform.ty == pytest.approx(-1.0)
    assert result.transform.angle_deg == 0.0
    assert result.rms_mm == pytest.approx(0.0)


@pytest.mark.parametrize("angle", [0.0, 1.5, -3.0, 90.0])
def test_recovers_rotation_and_translation(angle: float) -> None:
    truth = BoardTransform(25.0, -7.5, angle)
    result = fit_transform(DESIGN, _measure(truth))
    assert result.transform.angle_deg == pytest.approx(angle, abs=1e-9)
    assert result.transform.tx == pytest.approx(25.0)
    assert result.transform.ty == pytest.approx(-7.5)
    assert result.max_mm < 1e-9


def test_scale_only_when_allowed() -> None:
    truth = BoardTransform(1.0, 2.0, 2.0, 1.002)
    measured = _measure(truth)
    rigid = fit_transform(DESIGN, measured)
    assert rigid.transform.scale == 1.0
    assert rigid.max_mm > 0.01
    scaled = fit_transform(DESIGN, measured, allow_scale=True)
    assert scaled.transform.scale == pytest.approx(1.002)
    assert scaled.max_mm < 1e-9


def test_noise_gives_residuals() -> None:
    measured = _measure(BoardTransform(5.0, 5.0, 1.0))
    measured[2] = (measured[2][0] + 0.1, measured[2][1])
    result = fit_transform(DESIGN, measured)
    assert 0.0 < result.rms_mm < 0.1
    assert result.max_mm >= result.rms_mm


def test_errors() -> None:
    with pytest.raises(ValueError):
        fit_transform([], [])
    with pytest.raises(ValueError):
        fit_transform([(0.0, 0.0)], [])
    with pytest.raises(ValueError):
        fit_transform([(1.0, 1.0), (1.0, 1.0)], [(0.0, 0.0), (0.0, 0.0)])


def test_apply_to_steps_moves_targets_and_rotation() -> None:
    steps: list[dict[str, float | str]] = [
        {"part_code": "R1", "target_x": 10.0, "target_y": 0.0, "rotation": 0.0}
    ]
    out = apply_to_steps(steps, BoardTransform(1.0, 1.0, 90.0))
    assert out[0]["target_x"] == pytest.approx(1.0)
    assert out[0]["target_y"] == pytest.approx(11.0)
    assert out[0]["rotation"] == pytest.approx(90.0)
    assert steps[0]["target_x"] == 10.0  # input untouched


def test_panelize_with_skips() -> None:
    steps: list[dict[str, float | str]] = [{"part_code": "C1", "target_x": 1.0, "target_y": 2.0}]
    panel = Panel(3, 2, 50.0, 40.0, parse_skip("2,1; 3,2"))
    out = panelize(steps, panel)
    assert panel.board_count == 4
    assert len(out) == 4
    assert board_labels(out) == ["1,1", "3,1", "1,2", "2,2"]
    last = out[-1]
    assert (last["target_x"], last["target_y"]) == (51.0, 42.0)


def test_parse_skip_rejects_bad_input() -> None:
    assert parse_skip("") == frozenset()
    with pytest.raises(ValueError):
        parse_skip("1")
    with pytest.raises(ValueError):
        parse_skip("0,1")
    with pytest.raises(ValueError):
        Panel(0, 1)


ASCII_POS = """### Module positions - created on 2026
## Unit = mm, Angle = deg.
## Side : All
# Ref     Val       Package                PosX       PosY       Rot  Side
C1        100n      C_0603_1608Metric     10.0000    -5.0000   90.0000  top
R7        10k       R_0402_1005Metric     12.5000     3.0000    0.0000  top
U1        STM32     LQFP-32_7x7mm_P0.8mm  30.0000    20.0000  180.0000  bottom
## End
"""

CSV_POS = """Ref,Val,Package,PosX,PosY,Rot,Side
"C1","100n","C_0805_2012Metric",1.5,2.5,270,top
"bad","x","y","nan?","",0,top
"""


def test_parse_ascii_pos() -> None:
    entries = parse_pos(ASCII_POS)
    assert [e.ref for e in entries] == ["C1", "R7", "U1"]
    assert entries[0].x_mm == 10.0 and entries[0].rotation_deg == 90.0
    assert entries[2].side == "bottom"


def test_parse_inch_pos() -> None:
    entries = parse_pos(ASCII_POS.replace("Unit = mm", "Unit = inches"))
    assert entries[0].x_mm == pytest.approx(254.0)


def test_parse_csv_pos() -> None:
    entries = parse_pos("﻿" + CSV_POS)
    assert len(entries) == 1
    assert entries[0].footprint == "C_0805_2012Metric"


def test_footprint_mapping_and_rows() -> None:
    assert map_footprint("C_0603_1608Metric") == "0603"
    assert map_footprint("LQFP-32_7x7mm_P0.8mm") == "QFP-32"
    assert map_footprint("Custom_FP", {"Custom_FP": "SOT-23"}) == "SOT-23"
    assert map_footprint("Unknown_FP") == "Unknown_FP"
    rows = to_rows(parse_pos(ASCII_POS), "top", feeder_for={"0603": "f1"})
    assert rows[0] == ("100n", "f1", "0603", 10.0, -5.0, 90.0)
    assert len(rows) == 2  # bottom side skipped
    assert not math.isnan(rows[1][3])


def test_placement_file_guard(tmp_path: Path) -> None:
    from pnp_app import kicad_pos

    with pytest.raises(ValueError):
        kicad_pos.read_placement_text(tmp_path)  # a folder
    big = tmp_path / "big.pos"
    big.write_bytes(b"x")
    original = kicad_pos.MAX_PLACEMENT_FILE_BYTES
    kicad_pos.MAX_PLACEMENT_FILE_BYTES = 0
    try:
        with pytest.raises(ValueError, match="quá lớn"):
            kicad_pos.read_placement_text(big)
    finally:
        kicad_pos.MAX_PLACEMENT_FILE_BYTES = original
