"""Scenario definition: layout, seed, speed, fault schedule and expectations."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from pnp_simlab.engine.events import SimEvent


class FaultSpecModel(BaseModel):
    """One scheduled fault in a scenario file."""

    kind: str
    mode: str = "manual"
    at_time_s: float = 0.0
    after_picks: int = 0
    probability: float = 0.0
    target: str = ""
    value: float = 0.0


class Expectation(BaseModel):
    """What the scenario run must achieve."""

    min_placements: int = 0
    max_error_mm: float = 1.0
    app_error_codes: list[str] = Field(default_factory=list)
    feeder_errors: list[str] = Field(default_factory=list)


class Scenario(BaseModel):
    """A complete automated scenario."""

    name: str = "scenario"
    layout: str
    seed: int = 1
    speed: float = 10.0
    max_placements: int = 5
    faults: list[FaultSpecModel] = Field(default_factory=list)
    expectations: Expectation = Field(default_factory=Expectation)

    @classmethod
    def load(cls, path: Path) -> Scenario:
        """Read a scenario from YAML."""
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return cls.model_validate(data)


@dataclass
class ScenarioResult:
    """Everything a scenario run produced, ready for the report."""

    name: str
    passed: bool
    checks: list[tuple[str, bool, str]] = field(default_factory=list)
    placements: int = 0
    max_error_mm: float = 0.0
    app_errors: list[str] = field(default_factory=list)
    feeder_errors: list[str] = field(default_factory=list)
    events: list[SimEvent] = field(default_factory=list)
