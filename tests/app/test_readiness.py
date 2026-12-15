"""Tests of the pre-run checklist logic and the Chuẩn bị chạy page."""
from __future__ import annotations

import pytest
import yaml
from pytestqt.qtbot import QtBot

from pnp_app.readiness import FeederStock, ReadinessInputs, evaluate, is_calibrated
from pnp_app.ui.calibration_page import calibration_path
from pnp_app.ui.safety import OPERATOR_PAGES
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout

READY = ReadinessInputs(
    machine_state="IDLE",
    feeders=(FeederStock("f1", 50),),
    calibrated=True,
    job_feeders=("f1", "f1"),
)


def test_all_ok_is_ready() -> None:
    result = evaluate(READY)
    assert result.ready
    assert result.blocking() == []
    assert result.step("ready").ok


def test_disconnected_blocks_connect_and_home() -> None:
    result = evaluate(ReadinessInputs(machine_state="DISCONNECTED"))
    assert not result.step("connect").ok
    assert not result.step("home").ok
    assert not result.ready


def test_connected_but_not_homed() -> None:
    result = evaluate(ReadinessInputs(machine_state="CONNECTED"))
    assert result.step("connect").ok and not result.step("home").ok


@pytest.mark.parametrize(
    ("feeders", "needle"),
    [
        ((FeederStock("f1", 1),), "còn 1/2"),
        ((FeederStock("f1", 9, jammed=True),), "kẹt"),
        ((FeederStock("f2", 9),), "không có feeder 'f1'"),
    ],
)
def test_feeder_problems(feeders: tuple[FeederStock, ...], needle: str) -> None:
    from dataclasses import replace

    step = evaluate(replace(READY, feeders=feeders)).step("feeders")
    assert not step.ok and needle in step.detail


def test_unknown_remaining_is_accepted() -> None:
    from dataclasses import replace

    assert evaluate(replace(READY, feeders=(FeederStock("f1", None),))).ready


def test_job_checks() -> None:
    from dataclasses import replace

    assert "chưa có dòng" in evaluate(replace(READY, job_feeders=())).step("job").detail
    bad = evaluate(replace(READY, unknown_packages=("X99",))).step("job")
    assert not bad.ok and "X99" in bad.detail
    assert not evaluate(replace(READY, invalid_rows=1)).step("job").ok


def test_is_calibrated() -> None:
    assert not is_calibrated(None)
    assert not is_calibrated({})
    assert not is_calibrated({"a": "x", "b": True})
    assert is_calibrated({"nozzle1_offset_x_mm": 0.0})


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_prep_page_is_for_operators(window: UnifiedWindow) -> None:
    assert "Chuẩn bị chạy" in OPERATOR_PAGES
    window.open_page("Chuẩn bị chạy")
    assert window.pages.currentWidget() is window.prep_page


def test_start_locked_until_ready(window: UnifiedWindow, qtbot: QtBot) -> None:
    run = window.run_page
    window.prep_page.confirm = lambda _t, _x: True
    assert not run.btn_run.isEnabled()
    assert run.btn_override.isHidden()  # operators cannot bypass
    assert window.prep_page.marks["connect"].text() == "✖"
    window.prep_page.buttons["connect"].click()
    qtbot.waitUntil(lambda: window.prep_page.marks["connect"].text() == "✔", timeout=5000)
    window.prep_page.buttons["home"].click()
    qtbot.waitUntil(lambda: window.prep_page.marks["home"].text() == "✔", timeout=10000)
    calibration_path().write_text(yaml.safe_dump({"nozzle1_offset_x_mm": 0.0}), encoding="utf-8")
    window.job_page.add_row(feeder_id="f1")
    window.prep_page.refresh()
    assert window.prep_page.readiness.ready, window.prep_page.readiness.blocking()
    assert run.btn_run.isEnabled()


def test_engineer_can_override(window: UnifiedWindow) -> None:
    run = window.run_page
    run.confirm = lambda _t, _x: True
    window.access.unlock("1234")
    assert not run.btn_override.isHidden()
    run.btn_override.click()
    assert run.btn_run.isEnabled()
    window.access.lock()
    assert not run.btn_run.isEnabled()


def test_prep_actions_navigate(window: UnifiedWindow) -> None:
    window.prep_page.buttons["job"].click()
    assert window.pages.currentWidget() is window.job_page
