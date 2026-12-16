"""Nozzle tips: which tip is mounted, which packages it fits, change procedure and log (no Qt)."""
from __future__ import annotations

import csv
import fnmatch
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from pnp_app.shift_log import csv_cell
from pnp_studio.config.profile import NozzleTip
from pnp_studio.core.paths import user_data_dir

NOZZLE_LOG = "nozzle_changes.csv"
LOG_FIELDS = ("time", "profile", "nozzle", "old_tip", "new_tip", "operator")
# Saved-position names visited by default when changing a tip.
DEFAULT_CHANGE_STEPS = ["Thay nozzle"]


def tip_fits(tip: NozzleTip, package: str) -> bool:
    """True when ``package`` matches one of the tip's patterns (no pattern = any package)."""
    if not tip.packages:
        return True
    name = package.upper()
    return any(fnmatch.fnmatch(name, pattern.upper()) for pattern in tip.packages)


def unfit_packages(tip: NozzleTip | None, packages: list[str]) -> list[str]:
    """Packages of a job that the mounted tip cannot pick (all when nothing is mounted)."""
    if tip is None:
        return []  # unknown tip: nothing to check against
    return sorted({p for p in packages if not tip_fits(tip, p)})


def best_tip(tips: list[NozzleTip], package: str) -> NozzleTip | None:
    """Smallest tip fitting a package (specific patterns win over catch-all tips)."""
    fitting = [t for t in tips if tip_fits(t, package)]
    fitting.sort(key=lambda t: (not t.packages, t.diameter_mm))
    return fitting[0] if fitting else None


@dataclass
class ChangePlan:
    """Positions to visit when changing a tip, resolved against the saved positions."""

    steps: list[str] = field(default_factory=lambda: list(DEFAULT_CHANGE_STEPS))

    def resolve(self, positions: dict[str, dict[str, float]]) -> list[tuple[str, dict[str, float]]]:
        """(name, target) of every step; raises ValueError for an unknown position."""
        missing = [name for name in self.steps if name not in positions]
        if missing:
            raise ValueError("Chưa lưu vị trí: " + ", ".join(missing))
        return [(name, dict(positions[name])) for name in self.steps]


def log_path() -> Path:
    return user_data_dir() / NOZZLE_LOG


def append_change(
    profile: str, nozzle: str, old_tip: str, new_tip: str, operator: str = "",
    when: datetime | None = None, path: Path | None = None,
) -> Path:
    """Append one tip change to the CSV log."""
    target = path or log_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    new_file = not target.exists()
    with target.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if new_file:
            writer.writerow(LOG_FIELDS)
        stamp = (when or datetime.now()).isoformat(timespec="seconds")
        writer.writerow(
            [csv_cell(str(value)) for value in (stamp, profile, nozzle, old_tip, new_tip, operator)]
        )
    return target


def read_changes(path: Path | None = None) -> list[dict[str, str]]:
    """Every logged tip change, oldest first."""
    target = path or log_path()
    if not target.is_file():
        return []
    with target.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))
