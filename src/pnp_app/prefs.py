"""User interface preferences of the unified app, stored in the user data directory."""
from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

import yaml

from pnp_studio.core.paths import atomic_write_text, user_data_dir

PREFS_FILE = "ui_prefs.yaml"
LARGE_FONT_SCALE = 1.25
DEFAULT_MAINTENANCE_WARN_RATIO = 0.10


@dataclass
class UiPrefs:
    """Display and operator preferences kept between sessions."""

    dark_theme: bool = False
    large_font: bool = False
    operator_name: str = ""
    active_profile: str = ""
    maintenance_warn_ratio: float = DEFAULT_MAINTENANCE_WARN_RATIO
    engineer_pin_hash: str = ""

    @property
    def font_scale(self) -> float:
        """Factor applied to every font size of the app."""
        return LARGE_FONT_SCALE if self.large_font else 1.0


def prefs_path() -> Path:
    """Where the preferences are stored."""
    return user_data_dir() / PREFS_FILE


def _coerce(name: str, value: Any, default: Any) -> Any:
    if isinstance(default, bool):
        return bool(value)
    if isinstance(default, float):
        try:
            ratio = float(value)
        except (TypeError, ValueError):
            return default
        return ratio if 0.0 <= ratio <= 1.0 else default
    return str(value).strip()[:40] if name == "operator_name" else str(value).strip()


def load_prefs(path: Path | None = None) -> UiPrefs:
    """Read the preferences; missing or broken files give the defaults."""
    target = path or prefs_path()
    prefs = UiPrefs()
    if not target.is_file():
        return prefs
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return prefs
    if not isinstance(data, dict):
        return prefs
    for field in fields(UiPrefs):
        if field.name in data and data[field.name] is not None:
            default = getattr(prefs, field.name)
            setattr(prefs, field.name, _coerce(field.name, data[field.name], default))
    return prefs


def save_prefs(prefs: UiPrefs, path: Path | None = None) -> Path:
    """Write the preferences and return the file path."""
    target = path or prefs_path()
    atomic_write_text(target, yaml.safe_dump(asdict(prefs), allow_unicode=True, sort_keys=False))
    return target
