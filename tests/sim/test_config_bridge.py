"""Tests for the layout <-> MachineConfig bridge."""
from __future__ import annotations

import pytest

from pnp_simlab.model.config_bridge import (
    MOTION_PORT,
    check_reply_templates,
    config_to_layout,
    layout_to_config,
    position_reply,
    sensor_reply,
)
from pnp_simlab.model.layout import Layout
from pnp_simlab.model.validation import validate_layout


def test_layout_to_config_is_valid(base_layout: Layout) -> None:
    cfg = layout_to_config(base_layout)
    assert cfg.motion.driver == "gcode"
    assert cfg.motion.port == MOTION_PORT
    assert [axis.name for axis in cfg.axes] == ["X", "Y", "Z1", "Z2", "A", "B"]
    assert [nozzle.id for nozzle in cfg.nozzles] == ["n1", "n2"]
    assert cfg.sensors == ["n1_pressure", "n2_pressure"]
    assert cfg.safe_z_mm == pytest.approx(-2.0)


def test_config_roundtrip_is_stable(base_layout: Layout) -> None:
    cfg = layout_to_config(base_layout)
    rebuilt = layout_to_config(config_to_layout(cfg))
    assert rebuilt == cfg


def test_config_to_layout_is_valid(base_layout: Layout) -> None:
    layout = config_to_layout(layout_to_config(base_layout))
    assert validate_layout(layout) == []


def test_reply_templates_match_default_config(base_layout: Layout) -> None:
    cfg = layout_to_config(base_layout)
    assert check_reply_templates(cfg) == []


def test_position_reply_uses_axis_letters(base_layout: Layout) -> None:
    cfg = layout_to_config(base_layout)
    line = position_reply(cfg, {"X": 1.0, "Y": 2.0, "Z1": -3.0, "Z2": -4.0, "A": 5.0, "B": 6.0})
    assert line == "X:1.000 Y:2.000 Z:-3.000 U:-4.000 A:5.000 B:6.000"


def test_sensor_reply_format() -> None:
    assert sensor_reply(0, -55.0) == "P1:-55.0"
    assert sensor_reply(1, 0.0) == "P2:0.0"


def test_broken_position_regex_is_reported(base_layout: Layout) -> None:
    cfg = layout_to_config(base_layout)
    cfg.gcode.position_regex = r"POS:(?P<X>\d+)"
    problems = check_reply_templates(cfg)
    assert problems
    assert "position_regex" in problems[0]


def test_broken_sensor_regex_is_reported(base_layout: Layout) -> None:
    cfg = layout_to_config(base_layout)
    cfg.gcode.sensor_regex["n1_pressure"] = r"VAC:(?P<value>\d+)"
    problems = check_reply_templates(cfg)
    assert any("n1_pressure" in problem for problem in problems)


def test_four_nozzle_layout_uses_distinct_letters(base_layout: Layout) -> None:
    head = base_layout.first("head")
    assert head is not None
    head.nozzle_count = 4
    head.nozzle_offset_x_mm = [0.0, 10.0, 20.0, 30.0]
    head.nozzle_offset_y_mm = [0.0, 0.0, 0.0, 0.0]
    cfg = layout_to_config(base_layout)
    letters = [axis.gcode_letter for axis in cfg.axes]
    assert letters == ["X", "Y", "Z", "U", "V", "W", "A", "B", "C", "D"]
    assert len(set(letters)) == len(letters)
    assert check_reply_templates(cfg) == []
