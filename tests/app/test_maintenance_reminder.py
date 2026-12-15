"""Tests of the maintenance schedule logic and the dashboard reminder."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
import yaml
from pytestqt.qtbot import QtBot

from pnp_app.maintenance_schedule import (
    DEFAULT_TASKS,
    MaintenanceTask,
    load_schedule,
    reminder_text,
    schedule_path,
    task_status,
)
from pnp_app.prefs import UiPrefs, save_prefs
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout

NOW = datetime(2026, 12, 15, 8, 0)
TASK = MaintenanceTask("Tra dầu ray", 30)


def _log(stamp: str, action: str = "Tra dầu ray X") -> list[tuple[str, str, str]]:
    return [(stamp, action, "")]


def test_never_done_is_due() -> None:
    assert task_status(TASK, [], NOW, 0.1).level == "due"


def test_levels_by_remaining_fraction() -> None:
    assert task_status(TASK, _log("2026-12-01 08:00"), NOW, 0.1).level == "ok"  # 16 days left
    assert task_status(TASK, _log("2026-11-17 08:00"), NOW, 0.1).level == "soon"  # 2 days left
    assert task_status(TASK, _log("2026-11-01 08:00"), NOW, 0.1).level == "due"
    # A larger threshold turns "ok" into "soon".
    assert task_status(TASK, _log("2026-12-01 08:00"), NOW, 0.6).level == "soon"


def test_latest_matching_entry_wins_case_insensitive() -> None:
    log = _log("2026-10-01 08:00") + _log("2026-12-10 09:00", "TRA DẦU RAY Y") + _log("bad", "")
    status = task_status(TASK, log, NOW, 0.1)
    assert status.last_done == datetime(2026, 12, 10, 9, 0)
    assert "còn" in status.text()


def test_reminder_text() -> None:
    ok = task_status(TASK, _log("2026-12-14 08:00"), NOW, 0.1)
    assert reminder_text([ok]) == ""
    due = task_status(TASK, [], NOW, 0.1)
    assert "Tra dầu ray" in reminder_text([ok, due])


def test_custom_schedule_file(tmp_path: Path) -> None:
    path = tmp_path / "s.yaml"
    path.write_text(
        yaml.safe_dump({"tasks": [{"name": "Thay lọc", "interval_days": 60}, {"name": ""}]}),
        encoding="utf-8",
    )
    assert load_schedule(path) == (MaintenanceTask("Thay lọc", 60),)
    path.write_text("tasks: 3", encoding="utf-8")
    assert load_schedule(path) == DEFAULT_TASKS


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_dashboard_shows_reminder_and_opens_page(window: UnifiedWindow) -> None:
    assert not window.dashboard_page.maintenance_button.isHidden()
    assert "Bảo trì" in window.dashboard_page.maintenance_button.text()
    window.dashboard_page.maintenance_button.click()
    assert window.pages.currentWidget() is window.maintenance_page


def test_reminder_hidden_when_all_done(window: UnifiedWindow) -> None:
    schedule_path().write_text(
        yaml.safe_dump({"tasks": [{"name": "Vệ sinh nozzle", "interval_days": 7}]}),
        encoding="utf-8",
    )
    window.maintenance_page.add_entry("Vệ sinh nozzle")
    assert window.check_maintenance() == ""
    assert window.dashboard_page.maintenance_button.isHidden()


def test_threshold_comes_from_prefs(qtbot: QtBot, base_layout: Layout) -> None:
    save_prefs(UiPrefs(maintenance_warn_ratio=1.0))
    schedule_path().write_text(
        yaml.safe_dump({"tasks": [{"name": "Vệ sinh nozzle", "interval_days": 7}]}),
        encoding="utf-8",
    )
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    main.maintenance_page.add_entry("Vệ sinh nozzle")
    assert "sắp đến hạn" in main.check_maintenance()
