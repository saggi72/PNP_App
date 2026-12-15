"""Maintenance schedule: which periodic tasks are due, from the maintenance log (no Qt)."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from pnp_studio.core.paths import user_data_dir

SCHEDULE_FILE = "maintenance_schedule.yaml"
LOG_TIME_FORMAT = "%Y-%m-%d %H:%M"


@dataclass(frozen=True)
class MaintenanceTask:
    """A periodic task; done when a log action contains ``name`` (case-insensitive)."""

    name: str
    interval_days: float


DEFAULT_TASKS: tuple[MaintenanceTask, ...] = (
    MaintenanceTask("Vệ sinh nozzle", 7),
    MaintenanceTask("Vệ sinh camera", 14),
    MaintenanceTask("Tra dầu ray", 30),
    MaintenanceTask("Kiểm tra dây đai", 90),
)


@dataclass(frozen=True)
class TaskStatus:
    """Where a task stands: ``ok``, ``soon`` or ``due``."""

    task: MaintenanceTask
    level: str
    last_done: datetime | None
    remaining_days: float

    def text(self) -> str:
        """Short Vietnamese description."""
        if self.last_done is None:
            return f"{self.task.name}: chưa có lần nào trong nhật ký"
        if self.level == "due":
            return f"{self.task.name}: quá hạn {-self.remaining_days:.0f} ngày"
        return f"{self.task.name}: còn {self.remaining_days:.0f} ngày"


def schedule_path() -> Path:
    """Where a custom schedule is stored."""
    return user_data_dir() / SCHEDULE_FILE


def load_schedule(path: Path | None = None) -> tuple[MaintenanceTask, ...]:
    """Tasks from the schedule file, or the defaults when it is missing or broken."""
    target = path or schedule_path()
    if not target.is_file():
        return DEFAULT_TASKS
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return DEFAULT_TASKS
    tasks: list[MaintenanceTask] = []
    items = data.get("tasks", []) if isinstance(data, dict) else []
    for item in items if isinstance(items, list) else []:
        try:
            name = str(item["name"]).strip()
            days = float(item["interval_days"])
        except (KeyError, TypeError, ValueError):
            continue
        if name and days > 0:
            tasks.append(MaintenanceTask(name, days))
    return tuple(tasks) or DEFAULT_TASKS


def last_done(task: MaintenanceTask, entries: Iterable[tuple[str, str, str]]) -> datetime | None:
    """Latest log time whose action mentions the task."""
    latest: datetime | None = None
    needle = task.name.casefold()
    for stamp, action, _note in entries:
        if needle not in action.casefold():
            continue
        try:
            when = datetime.strptime(stamp.strip(), LOG_TIME_FORMAT)
        except ValueError:
            continue
        if latest is None or when > latest:
            latest = when
    return latest


def task_status(
    task: MaintenanceTask,
    entries: Iterable[tuple[str, str, str]],
    now: datetime,
    warn_ratio: float,
) -> TaskStatus:
    """``due`` when overdue or never done, ``soon`` within ``warn_ratio`` of the interval."""
    done = last_done(task, entries)
    if done is None:
        return TaskStatus(task, "due", None, 0.0)
    remaining = (done + timedelta(days=task.interval_days) - now).total_seconds() / 86400.0
    if remaining <= 0:
        level = "due"
    elif remaining <= task.interval_days * warn_ratio:
        level = "soon"
    else:
        level = "ok"
    return TaskStatus(task, level, done, remaining)


def schedule_status(
    tasks: Iterable[MaintenanceTask],
    entries: Iterable[tuple[str, str, str]],
    now: datetime,
    warn_ratio: float,
) -> list[TaskStatus]:
    """Status of every task."""
    log = list(entries)
    return [task_status(task, log, now, warn_ratio) for task in tasks]


def reminder_text(statuses: Iterable[TaskStatus]) -> str:
    """One line for the dashboard, '' when nothing needs attention."""
    items = list(statuses)
    due = [s for s in items if s.level == "due"]
    soon = [s for s in items if s.level == "soon"]
    if not due and not soon:
        return ""
    parts = []
    if due:
        parts.append(f"{len(due)} việc đến hạn/quá hạn ({', '.join(s.task.name for s in due)})")
    if soon:
        parts.append(f"{len(soon)} việc sắp đến hạn ({', '.join(s.task.name for s in soon)})")
    return "Bảo trì: " + "; ".join(parts) + " — bấm để mở trang Bảo trì"
