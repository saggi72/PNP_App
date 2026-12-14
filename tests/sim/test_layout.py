"""Tests for the SimLab layout model and validation."""
from __future__ import annotations

from pathlib import Path

from pnp_simlab.model.components import (
    Fiducial,
    Head,
    ICTray,
    PcbTable,
    Placement,
    StripFeeder,
    TapeFeeder,
)
from pnp_simlab.model.layout import Layout
from pnp_simlab.model.validation import validate_layout


def issue_codes(layout: Layout) -> set[str]:
    return {issue.code for issue in validate_layout(layout)}


def test_base_layout_is_valid(base_layout: Layout) -> None:
    assert validate_layout(base_layout) == []


def test_save_and_load_roundtrip(base_layout: Layout, tmp_path: Path) -> None:
    path = tmp_path / "layout.yaml"
    base_layout.save(path)
    loaded = Layout.load(path)
    assert loaded == base_layout


def test_missing_required_component_is_reported(base_layout: Layout) -> None:
    base_layout.components = [c for c in base_layout.components if c.kind != "pcb_table"]
    issues = validate_layout(base_layout)
    assert any(issue.code == "missing_component" and "pcb_table" in issue.message for issue in issues)
    assert all(issue.fix for issue in issues)


def test_missing_feeder_is_reported(base_layout: Layout) -> None:
    base_layout.components = [c for c in base_layout.components if c.kind != "tape_feeder"]
    assert "missing_component" in issue_codes(base_layout)


def test_duplicate_component_kind_is_reported(base_layout: Layout) -> None:
    base_layout.components.append(Head(id="head2"))
    assert "duplicate_component" in issue_codes(base_layout)


def test_duplicate_id_is_reported(base_layout: Layout) -> None:
    base_layout.components.append(StripFeeder(id="f1", x_mm=60.0, y_mm=340.0))
    assert "duplicate_id" in issue_codes(base_layout)


def test_unreachable_component_is_reported(base_layout: Layout) -> None:
    base_layout.components.append(ICTray(id="tray", x_mm=450.0, y_mm=450.0))
    issues = validate_layout(base_layout)
    unreachable = [issue for issue in issues if issue.code == "unreachable"]
    assert unreachable
    assert "Move" in unreachable[0].fix


def test_overlapping_components_are_reported(base_layout: Layout) -> None:
    base_layout.components.append(StripFeeder(id="s1", x_mm=60.0, y_mm=340.0))
    base_layout.components.append(StripFeeder(id="s2", x_mm=65.0, y_mm=345.0))
    assert "overlap" in issue_codes(base_layout)


def test_duplicate_slot_is_reported(base_layout: Layout) -> None:
    base_layout.components.append(TapeFeeder(id="f2", x_mm=40.0, y_mm=340.0, slot=0, rail_id="rail"))
    assert "duplicate_slot" in issue_codes(base_layout)


def test_slot_out_of_range_is_reported(base_layout: Layout) -> None:
    base_layout.components.append(TapeFeeder(id="f2", x_mm=40.0, y_mm=340.0, slot=99, rail_id="rail"))
    assert "slot_out_of_range" in issue_codes(base_layout)


def test_unknown_rail_is_reported(base_layout: Layout) -> None:
    base_layout.components.append(TapeFeeder(id="f2", x_mm=40.0, y_mm=340.0, slot=1, rail_id="nope"))
    assert "unknown_rail" in issue_codes(base_layout)


def test_bad_fiducial_count_is_reported(base_layout: Layout) -> None:
    table = base_layout.first("pcb_table")
    assert isinstance(table, PcbTable)
    table.fiducials = [Fiducial(x_mm=10.0, y_mm=10.0)]
    assert "fiducials" in issue_codes(base_layout)


def test_nozzle_offset_length_mismatch_is_reported(base_layout: Layout) -> None:
    head = base_layout.first("head")
    assert isinstance(head, Head)
    head.nozzle_offset_x_mm = [0.0]
    assert "nozzle_offsets" in issue_codes(base_layout)


def test_placement_outside_board_is_reported(base_layout: Layout) -> None:
    table = base_layout.first("pcb_table")
    assert isinstance(table, PcbTable)
    table.placements = [Placement(ref="R1", x_mm=999.0, y_mm=10.0)]
    assert "placement_outside_board" in issue_codes(base_layout)
