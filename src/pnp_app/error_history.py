"""Recent machine errors with their time, kept in the user data directory."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import yaml

from pnp_studio.core.errors import ERROR_CATALOG, ErrorCode
from pnp_studio.core.paths import atomic_write_text, user_data_dir

HISTORY_FILE = "error_history.yaml"
MAX_RECORDS = 200


@dataclass(frozen=True)
class ErrorRecord:
    """One error shown to the user."""

    time: str
    code: str
    title: str
    detail: str

    def summary(self) -> str:
        """One line for lists: ``time · code · title — detail``."""
        text = f"{self.time} · {self.code} · {self.title}"
        return f"{text} — {self.detail}" if self.detail else text


def error_title(code: str) -> str:
    """Vietnamese title of a catalogued code, or the code itself."""
    try:
        return ERROR_CATALOG[ErrorCode(code)].title_vi
    except (KeyError, ValueError):
        return "Lỗi"


def history_path() -> Path:
    """Where the error history is stored."""
    return user_data_dir() / HISTORY_FILE


class ErrorHistory:
    """Bounded list of recent errors, newest last, persisted as YAML."""

    def __init__(self, path: Path | None = None, limit: int = MAX_RECORDS) -> None:
        self.path = path
        self.limit = limit
        self._records: list[ErrorRecord] = []

    def _target(self) -> Path:
        return self.path if self.path is not None else history_path()

    @property
    def records(self) -> list[ErrorRecord]:
        """Copy of the records, oldest first."""
        return list(self._records)

    def add(self, code: str, detail: str = "", when: datetime | None = None) -> ErrorRecord:
        """Record an error, trim to the limit and save."""
        stamp = (when or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
        record = ErrorRecord(stamp, code, error_title(code), detail)
        self._records.append(record)
        del self._records[: max(len(self._records) - self.limit, 0)]
        self.save()
        return record

    def recent(self, count: int = 20) -> list[ErrorRecord]:
        """The newest ``count`` records, newest first."""
        return list(reversed(self._records[-count:]))

    def clear(self) -> None:
        """Forget every record."""
        self._records.clear()
        self.save()

    def save(self) -> None:
        """Write the records; IO errors are ignored (the history is best effort)."""
        data = {"errors": [asdict(record) for record in self._records]}
        try:
            atomic_write_text(
                self._target(), yaml.safe_dump(data, allow_unicode=True, sort_keys=False)
            )
        except OSError:
            return

    def load(self) -> None:
        """Read the records; a missing or broken file gives an empty history."""
        self._records = []
        target = self._target()
        if not target.is_file():
            return
        try:
            data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError):
            return
        items = data.get("errors", []) if isinstance(data, dict) else []
        for item in items if isinstance(items, list) else []:
            if isinstance(item, dict):
                self._records.append(
                    ErrorRecord(
                        str(item.get("time", "")),
                        str(item.get("code", "")),
                        str(item.get("title", "")),
                        str(item.get("detail", "")),
                    )
                )
        del self._records[: max(len(self._records) - self.limit, 0)]
