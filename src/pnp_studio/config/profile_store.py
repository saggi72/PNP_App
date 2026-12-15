"""Machine profiles on disk: create, duplicate, edit, delete, import, export, back up."""
from __future__ import annotations

import os
import re
import tempfile
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from pnp_studio.config.profile import PROFILE_SCHEMA_VERSION, MachineProfile
from pnp_studio.config.store import _backup_existing
from pnp_studio.core.errors import ErrorCode, PnpError
from pnp_studio.core.paths import user_data_dir

PROFILE_DIR = "profiles"

# Windows device names that can never be file names (any extension).
RESERVED_NAMES = frozenset(
    {"con", "prn", "aux", "nul"}
    | {f"com{i}" for i in range(1, 10)}
    | {f"lpt{i}" for i in range(1, 10)}
)

ProfileMigration = Callable[[dict[str, Any]], dict[str, Any]]
PROFILE_MIGRATIONS: dict[int, ProfileMigration] = {
    0: lambda data: data,  # version 0 (no field) has the same shape as version 1
}


def safe_file_stem(name: str) -> str:
    """ASCII, lower-case file stem for a profile name; never a Windows device name."""
    text = unicodedata.normalize("NFKD", name.replace("đ", "d").replace("Đ", "D"))
    text = text.encode("ascii", "ignore").decode("ascii").lower()
    stem = re.sub(r"[^a-z0-9]+", "_", text).strip("_") or "profile"
    if stem.split(".")[0] in RESERVED_NAMES:
        stem = f"p_{stem}"
    return stem[:60]


def migrate_profile(data: dict[str, Any]) -> dict[str, Any]:
    """Bring raw profile data up to :data:`PROFILE_SCHEMA_VERSION`."""
    version = int(data.get("schema_version", 0))
    while version < PROFILE_SCHEMA_VERSION:
        migration = PROFILE_MIGRATIONS.get(version)
        if migration is None:
            raise PnpError(ErrorCode.CONFIG_INVALID, f"no profile migration from {version}")
        data = migration(data)
        version += 1
        data["schema_version"] = version
    return data


def parse_profile(text: str, source: str = "<text>") -> MachineProfile:
    """Validate YAML text as a profile; PnpError E901 with readable details."""
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PnpError(ErrorCode.CONFIG_INVALID, f"{source}: YAML lỗi: {exc}") from exc
    if not isinstance(raw, dict):
        raise PnpError(ErrorCode.CONFIG_INVALID, f"{source}: cần một mapping YAML")
    try:
        return MachineProfile.model_validate(migrate_profile(raw))
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in error['loc']) or '<root>'}: {error['msg']}"
            for error in exc.errors()
        )
        raise PnpError(ErrorCode.CONFIG_INVALID, f"{source}: {details}") from exc


def dump_profile(profile: MachineProfile) -> str:
    """YAML text of a profile."""
    return yaml.safe_dump(profile.model_dump(mode="json"), allow_unicode=True, sort_keys=False)


class ProfileStore:
    """Profiles stored as one YAML file each under ``<user data>/profiles``."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root if root is not None else user_data_dir() / PROFILE_DIR
        self.root.mkdir(parents=True, exist_ok=True)

    def path_for(self, name: str) -> Path:
        """File of a profile name."""
        return self.root / f"{safe_file_stem(name)}.yaml"

    def names(self) -> list[str]:
        """Names of every readable profile, sorted."""
        result: list[str] = []
        for path in sorted(self.root.glob("*.yaml")):
            try:
                result.append(parse_profile(path.read_text(encoding="utf-8"), path.name).name)
            except (OSError, PnpError):
                continue
        return sorted(result, key=str.casefold)

    def exists(self, name: str) -> bool:
        return self.path_for(name).is_file()

    def load(self, name: str) -> MachineProfile:
        """Read one profile by name."""
        path = self.path_for(name)
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise PnpError(ErrorCode.CONFIG_INVALID, f"{name}: {exc}") from exc
        return parse_profile(text, path.name)

    def save(self, profile: MachineProfile) -> Path | None:
        """Write atomically; the previous file is backed up first. Returns the backup."""
        path = self.path_for(profile.name)
        backup = _backup_existing(path)
        fd, tmp = tempfile.mkstemp(dir=self.root, prefix=f"{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(dump_profile(profile))
            os.replace(tmp, path)
        except OSError:
            Path(tmp).unlink(missing_ok=True)
            raise
        return backup

    def delete(self, name: str) -> None:
        """Remove a profile (a backup copy is kept)."""
        path = self.path_for(name)
        if path.is_file():
            _backup_existing(path)
            path.unlink()

    def duplicate(self, name: str, new_name: str) -> MachineProfile:
        """Copy a profile under a new name."""
        if self.exists(new_name):
            raise PnpError(ErrorCode.CONFIG_INVALID, f"hồ sơ {new_name!r} đã có")
        copy = self.load(name).model_copy(update={"name": new_name})
        self.save(copy)
        return copy

    def import_file(self, path: Path) -> MachineProfile:
        """Validate and store a profile from a YAML file."""
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise PnpError(ErrorCode.CONFIG_INVALID, f"{path}: {exc}") from exc
        profile = parse_profile(text, path.name)
        self.save(profile)
        return profile

    def export_file(self, name: str, path: Path) -> Path:
        """Write a profile to any YAML file."""
        path.write_text(dump_profile(self.load(name)), encoding="utf-8")
        return path
