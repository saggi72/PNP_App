"""Tests for scenario loading, running and reporting."""
from __future__ import annotations

import json
from pathlib import Path

from pnp_simlab.scenario.report import write_report
from pnp_simlab.scenario.runner import run_scenario
from pnp_simlab.scenario.scenario import Scenario

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCENARIOS = PROJECT_ROOT / "scenarios"


def test_scenario_load() -> None:
    scenario = Scenario.load(SCENARIOS / "smoke.yaml")
    assert scenario.name == "smoke"
    assert scenario.max_placements == 5
    assert scenario.expectations.min_placements == 5
    assert scenario.expectations.max_error_mm == 0.5


def test_smoke_scenario_passes() -> None:
    scenario = Scenario.load(SCENARIOS / "smoke.yaml")
    result = run_scenario(scenario, SCENARIOS)
    assert result.passed, result.checks
    assert result.placements == 5
    assert result.max_error_mm <= 0.5
    assert not result.app_errors


def test_feeder_jam_scenario_passes() -> None:
    scenario = Scenario.load(SCENARIOS / "feeder_jam.yaml")
    result = run_scenario(scenario, SCENARIOS)
    assert result.passed, result.checks
    assert "error: 0 jam" in result.feeder_errors
    assert result.placements == 0


def test_disconnect_scenario_passes() -> None:
    scenario = Scenario.load(SCENARIOS / "disconnect.yaml")
    result = run_scenario(scenario, SCENARIOS)
    assert result.passed, result.checks
    assert "E102" in result.app_errors


def test_report_written(tmp_path: Path) -> None:
    scenario = Scenario.load(SCENARIOS / "smoke.yaml")
    result = run_scenario(scenario, SCENARIOS)
    markdown_path, json_path = write_report(result, tmp_path)
    assert markdown_path.exists()
    assert json_path.exists()
    markdown = markdown_path.read_text(encoding="utf-8")
    assert "# Báo cáo kịch bản: smoke" in markdown
    assert "ĐẠT" in markdown
    assert "| Kỳ vọng | Kết quả | Chi tiết |" in markdown
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["name"] == "smoke"
    assert data["passed"] is True
    assert data["placements"] == 5
    assert len(data["checks"]) == 2
    assert data["events"]
