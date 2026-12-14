"""Tests for configuration loading, saving, backups and migration."""
from __future__ import annotations

import importlib.resources
from pathlib import Path
from typing import Any

import pytest
import yaml

from pnp_studio.config import store
from pnp_studio.config.schema import MachineConfig
from pnp_studio.config.store import load_config, migrate, save_config
from pnp_studio.core.errors import ErrorCode, PnpError


def sample_config() -> MachineConfig:
    resource = importlib.resources.files("pnp_studio.config").joinpath("default_machine.yaml")
    return MachineConfig.model_validate(yaml.safe_load(resource.read_text(encoding="utf-8")))


def test_save_then_load_roundtrip(tmp_path: Path) -> None:
    cfg = sample_config()
    path = tmp_path / "machine.yaml"
    assert save_config(cfg, path) is None
    assert load_config(path) == cfg


def test_second_save_creates_backup(tmp_path: Path) -> None:
    cfg = sample_config()
    path = tmp_path / "machine.yaml"
    save_config(cfg, path)
    backup = save_config(cfg, path)
    assert backup is not None
    assert backup.parent == tmp_path / "backups"
    assert backup.is_file()


def test_backups_are_pruned_to_twenty(tmp_path: Path) -> None:
    cfg = sample_config()
    path = tmp_path / "machine.yaml"
    for _ in range(25):
        save_config(cfg, path)
    backups = list((tmp_path / "backups").glob("machine_*.yaml"))
    assert len(backups) == 20


def test_broken_yaml_raises_e901(tmp_path: Path) -> None:
    path = tmp_path / "machine.yaml"
    path.write_text("axes: [unclosed", encoding="utf-8")
    with pytest.raises(PnpError) as excinfo:
        load_config(path)
    assert excinfo.value.code is ErrorCode.CONFIG_INVALID


def test_missing_field_raises_e901_with_field_name(tmp_path: Path) -> None:
    resource = importlib.resources.files("pnp_studio.config").joinpath("default_machine.yaml")
    data = yaml.safe_load(resource.read_text(encoding="utf-8"))
    del data["safe_z_mm"]
    path = tmp_path / "machine.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(PnpError) as excinfo:
        load_config(path)
    assert excinfo.value.code is ErrorCode.CONFIG_INVALID
    assert "safe_z_mm" in str(excinfo.value)


def test_migrate_runs_sample_migration(monkeypatch: pytest.MonkeyPatch) -> None:
    def migration(data: dict[str, Any]) -> dict[str, Any]:
        updated = dict(data)
        updated["name"] = "migrated"
        return updated

    monkeypatch.setattr(store, "MIGRATIONS", {0: migration})
    result = migrate({"schema_version": 0})
    assert result["schema_version"] == 1
    assert result["name"] == "migrated"
