"""Load, save, back up and migrate machine configuration files."""
from __future__ import annotations

import os
import shutil
import tempfile
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from pnp_studio.config.schema import MachineConfig
from pnp_studio.core.errors import ErrorCode, PnpError

CURRENT_SCHEMA_VERSION = 1
MAX_BACKUPS = 20

Migration = Callable[[dict[str, Any]], dict[str, Any]]
MIGRATIONS: dict[int, Migration] = {}


def migrate(data: dict[str, Any]) -> dict[str, Any]:
    """Run migrations until the data reaches CURRENT_SCHEMA_VERSION."""
    version = int(data.get("schema_version", 0))
    while version < CURRENT_SCHEMA_VERSION:
        migration = MIGRATIONS.get(version)
        if migration is None:
            raise PnpError(
                ErrorCode.CONFIG_INVALID,
                f"no migration from schema_version {version}",
            )
        data = migration(data)
        version += 1
        data["schema_version"] = version
    return data


def load_config(path: Path) -> MachineConfig:
    """Read, migrate and validate a machine configuration file."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PnpError(ErrorCode.CONFIG_INVALID, f"{path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise PnpError(ErrorCode.CONFIG_INVALID, f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise PnpError(ErrorCode.CONFIG_INVALID, f"{path}: top level must be a mapping")
    data = migrate(raw)
    try:
        return MachineConfig.model_validate(data)
    except ValidationError as exc:
        details = "; ".join(_describe_error(error) for error in exc.errors())
        raise PnpError(ErrorCode.CONFIG_INVALID, f"{path}: {details}") from exc


def save_config(cfg: MachineConfig, path: Path) -> Path | None:
    """Write the configuration atomically; back up the previous file first."""
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = _backup_existing(path)
    text = yaml.safe_dump(cfg.model_dump(), allow_unicode=True, sort_keys=False)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f"{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp_name, path)
    except OSError:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return backup


def _describe_error(error: Mapping[str, Any]) -> str:
    location = ".".join(str(part) for part in error.get("loc", ())) or "<root>"
    return f"{location}: {error.get('msg', 'invalid value')}"


def _backup_existing(path: Path) -> Path | None:
    if not path.is_file():
        return None
    backup_dir = path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M%S")
    target = backup_dir / f"{path.stem}_{stamp}.yaml"
    counter = 1
    while target.exists():
        target = backup_dir / f"{path.stem}_{stamp}_{counter}.yaml"
        counter += 1
    shutil.copy2(path, target)
    _prune_backups(backup_dir, path.stem)
    return target


def _prune_backups(backup_dir: Path, stem: str) -> None:
    backups = sorted(backup_dir.glob(f"{stem}_*.yaml"))
    for old in backups[:-MAX_BACKUPS]:
        old.unlink(missing_ok=True)
