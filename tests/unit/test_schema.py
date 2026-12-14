"""Tests for the machine configuration schema."""
from __future__ import annotations

import importlib.resources
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from pnp_studio.config.schema import MachineConfig


def load_sample() -> dict[str, Any]:
    resource = importlib.resources.files("pnp_studio.config").joinpath("default_machine.yaml")
    data = yaml.safe_load(resource.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_sample_file_is_valid() -> None:
    cfg = MachineConfig.model_validate(load_sample())
    assert cfg.name
    assert len(cfg.axes) == 6
    assert cfg.safe_z_mm == pytest.approx(-2.0)
    assert cfg.motion.driver == "sim"
    assert cfg.sim.vacuum_ramp_s == pytest.approx(0.3)
    assert cfg.axis("X").soft_max_mm == pytest.approx(400.0)
    assert cfg.axis("Z1").gcode_letter == "Z"


def test_nozzle_referencing_unknown_axis_is_rejected() -> None:
    data = load_sample()
    data["nozzles"][0]["z_axis"] = "Z9"
    with pytest.raises(ValidationError):
        MachineConfig.model_validate(data)


def test_nozzle_referencing_unknown_actuator_is_rejected() -> None:
    data = load_sample()
    data["nozzles"][0]["vacuum_actuator"] = "n9_vac"
    with pytest.raises(ValidationError):
        MachineConfig.model_validate(data)


def test_soft_limit_reversed_is_rejected() -> None:
    data = load_sample()
    data["axes"][0]["soft_min_mm"] = 500.0
    with pytest.raises(ValidationError):
        MachineConfig.model_validate(data)


def test_duplicate_axis_name_is_rejected() -> None:
    data = load_sample()
    data["axes"][1]["name"] = data["axes"][0]["name"]
    with pytest.raises(ValidationError):
        MachineConfig.model_validate(data)


def test_duplicate_gcode_letter_is_rejected() -> None:
    data = load_sample()
    data["axes"][1]["gcode_letter"] = data["axes"][0]["gcode_letter"]
    with pytest.raises(ValidationError):
        MachineConfig.model_validate(data)


def test_missing_actuator_template_is_rejected() -> None:
    data = load_sample()
    del data["gcode"]["actuator_on"]["pump"]
    with pytest.raises(ValidationError):
        MachineConfig.model_validate(data)
