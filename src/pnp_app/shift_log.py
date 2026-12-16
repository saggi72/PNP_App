"""Shift log: one row per job run (who, how many parts, how long, CPH, errors, result)."""
from __future__ import annotations

import csv
import re
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path

from pnp_studio.core.paths import user_data_dir

LOG_FILE = "shift_log.csv"
SECONDS_PER_HOUR = 3600.0

HEADERS_VI = (
    "Bắt đầu",
    "Kết thúc",
    "Người vận hành",
    "Vai trò",
    "Số dòng job",
    "Đã đặt",
    "Thời gian (s)",
    "CPH",
    "Số lỗi",
    "Kết quả",
)


@dataclass(frozen=True)
class JobRecord:
    """One finished (or stopped) job."""

    started: str
    finished: str
    operator: str
    role: str
    total: int
    placed: int
    duration_s: float
    cph: float
    errors: int
    result: str

    def row(self) -> list[str]:
        """Values as text, in :data:`HEADERS_VI` order."""
        return [
            self.started,
            self.finished,
            self.operator,
            self.role,
            str(self.total),
            str(self.placed),
            f"{self.duration_s:.1f}",
            f"{self.cph:.0f}",
            str(self.errors),
            self.result,
        ]


def make_record(
    started: datetime,
    finished: datetime,
    operator: str,
    role: str,
    total: int,
    placed: int,
    errors: int,
    success: bool,
    message: str = "",
) -> JobRecord:
    """Build a record; CPH is placed parts per hour of wall time."""
    duration = max((finished - started).total_seconds(), 0.0)
    cph = placed / duration * SECONDS_PER_HOUR if duration > 0 and placed else 0.0
    result = "Hoàn thành" if success else ("Dừng: " + message if message else "Dừng")
    return JobRecord(
        started.strftime("%Y-%m-%d %H:%M:%S"),
        finished.strftime("%Y-%m-%d %H:%M:%S"),
        operator.strip() or "(chưa nhập tên)",
        role,
        total,
        placed,
        round(duration, 1),
        round(cph, 1),
        errors,
        result,
    )


def log_path() -> Path:
    """Where the shift log is stored."""
    return user_data_dir() / LOG_FILE


_KEYS = [field.name for field in fields(JobRecord)]


def append_record(record: JobRecord, path: Path | None = None) -> Path:
    """Append one record (writing the header for a new file)."""
    target = path or log_path()
    new = not target.is_file() or target.stat().st_size == 0
    with target.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=_KEYS)
        if new:
            writer.writeheader()
        writer.writerow(asdict(record))
    return target


def load_records(path: Path | None = None) -> list[JobRecord]:
    """Every record, oldest first; malformed rows are skipped."""
    target = path or log_path()
    if not target.is_file():
        return []
    records: list[JobRecord] = []
    with target.open("r", newline="", encoding="utf-8") as handle:
        for item in csv.DictReader(handle):
            try:
                records.append(
                    JobRecord(
                        item["started"],
                        item["finished"],
                        item["operator"],
                        item["role"],
                        int(item["total"]),
                        int(item["placed"]),
                        float(item["duration_s"]),
                        float(item["cph"]),
                        int(item["errors"]),
                        item["result"],
                    )
                )
            except (KeyError, TypeError, ValueError):
                continue
    return records


_NUMBER = re.compile(r"^[-+]?\d+(?:[.,]\d+)?$")


def csv_cell(value: str) -> str:
    """Neutralise spreadsheet formulas (CSV injection) in text a user typed (name, part code)."""
    if value and value[0] in "=+-@\t\r" and not _NUMBER.match(value):
        return "'" + value
    return value


def export_csv(records: list[JobRecord], path: Path) -> Path:
    """Write records with Vietnamese headers (UTF-8 with BOM so Excel reads the accents)."""
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(HEADERS_VI)
        for record in records:
            writer.writerow([csv_cell(value) for value in record.row()])
    return path
