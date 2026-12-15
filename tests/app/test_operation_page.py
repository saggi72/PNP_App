"""PnP operation screen (main operator HMI) and its pure helpers."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.hmi import (
    CanvasMapper,
    grid_lines,
    log_line,
    machine_area,
    part_state,
    placed_count,
)
from pnp_app.ui.safety import OPERATOR_PAGES
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout

POS = """# Ref Val Package PosX PosY Rot Side
C1 100n C_0603_1608Metric 10.0 20.0 90.0 top
R1 10k R_0603_1608Metric 30.0 5.0 0.0 top
"""


# -- pure helpers -----------------------------------------------------------------
def test_mapper_round_trip_and_y_up() -> None:
    mapper = CanvasMapper(-60.0, 0.0, 100.0, 100.0, 400.0, 300.0)
    px, py = mapper.to_canvas(50.0, 25.0)
    x, y = mapper.to_machine(px, py)
    assert (x, y) == pytest.approx((50.0, 25.0))
    _, low = mapper.to_canvas(0.0, 0.0)
    _, high = mapper.to_canvas(0.0, 100.0)
    assert high < low  # machine Y up is canvas Y down
    assert mapper.contains(-10.0, 50.0) and not mapper.contains(150.0, 50.0)


def test_machine_area_adds_feeder_bank() -> None:
    assert machine_area((0.0, 300.0), (0.0, 200.0), bank=60.0) == (-60.0, 0.0, 300.0, 200.0)


def test_grid_lines() -> None:
    assert grid_lines(0.0, 30.0, 10.0) == [0.0, 10.0, 20.0, 30.0]
    assert grid_lines(5.0, 25.0, 10.0) == [10.0, 20.0]
    assert grid_lines(0.0, 10.0, 0.0) == []


def test_part_state_and_count() -> None:
    assert part_state("done") == ("DONE", "ok")
    assert part_state("error") == ("ERROR", "danger")
    assert part_state("whatever")[0] == "PENDING"
    assert placed_count(["done", "skipped", "pending", "error"]) == 2


def test_log_line_kinds() -> None:
    when = datetime(2026, 1, 1, 8, 5, 9)
    assert log_line(">", "G28", when) == ("[08:05:09] >> G28", "sent")
    assert log_line("<", "ok", when)[1] == "reply"
    assert log_line("<", "error:2", when)[1] == "error"
    assert log_line("!", "Lỗi", when)[1] == "error"
    assert log_line("i", "Kết nối", when)[1] == "info"


# -- page ---------------------------------------------------------------------------
@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    main._confirm = lambda *_a: True  # type: ignore[method-assign]
    for page in (main.operation_page, main.job_page, main.run_page, main.prep_page):
        page.confirm = lambda *_a: True
    yield main
    main.close()


def _connect(window: UnifiedWindow, qtbot: QtBot) -> None:
    page = window.operation_page
    page.btn_connect.click()
    qtbot.waitUntil(lambda: page.btn_connect.text() == "Ngắt kết nối", timeout=5000)
    page.home()
    qtbot.waitUntil(lambda: page.jog_buttons["X+"].isEnabled(), timeout=10000)


def test_page_in_operator_group(window: UnifiedWindow) -> None:
    titles = [window.sidebar.item(i).text() for i in range(window.sidebar.count())]
    assert "Vận hành" in titles
    assert "Vận hành" in OPERATOR_PAGES


def test_controls_disabled_until_connected(window: UnifiedWindow) -> None:
    page = window.operation_page
    assert not page.jog_buttons["X+"].isEnabled()
    assert not page.jog_buttons["HOME"].isEnabled()
    assert not page.btn_vacuum.isEnabled()
    assert page.badge.text() == "● NGẮT KẾT NỐI"


def test_jog_updates_dro(window: UnifiedWindow, qtbot: QtBot) -> None:
    page = window.operation_page
    _connect(window, qtbot)
    assert page.badge.text() == "● ĐÃ KẾT NỐI"
    start = window.driver.get_position()["X"]
    page.set_jog_step(10.0)
    assert page.step_buttons[10.0].property("active") == "true"
    assert page.step_buttons[1.0].property("active") == "false"
    page.jog_buttons["X+"].click()
    qtbot.waitUntil(
        lambda: abs(float(page.dro["X"].text()) - (start + 10.0)) < 0.01, timeout=20000
    )


def test_vacuum_toggle(window: UnifiedWindow, qtbot: QtBot) -> None:
    page = window.operation_page
    _connect(window, qtbot)
    page.btn_vacuum.click()
    assert page.btn_vacuum.text() == "Bơm hút: ON"
    assert page.canvas.vacuum_on
    page.btn_vacuum.click()
    assert page.btn_vacuum.text() == "Bơm hút: OFF"


def test_table_mirrors_job_and_selection(window: UnifiedWindow, tmp_path: Path, qtbot: QtBot) -> None:
    page = window.operation_page
    path = tmp_path / "board.pos"
    path.write_text(POS, encoding="utf-8")
    assert page.load_file(path) == 2
    assert page.table.rowCount() == window.job_page.table.rowCount() == 2
    assert page.table.item(0, 2).text() == "0603"
    assert page.table.item(0, 6).text() == "90"
    assert page.table.item(0, 7).text() == "PENDING"
    assert "0 / 2 đã gắp" in page.table_header.text()
    page.table.setCurrentCell(1, 0)
    assert page.table.currentRow() == 1
    assert len(page.placements()) == 2
    assert "Nạp 2 linh kiện" in page.log_view.toPlainText()


def test_sample_and_reset(window: UnifiedWindow) -> None:
    page = window.operation_page
    page.load_sample()
    assert page.table.rowCount() == 4
    page._states[0] = "done"
    page.reset_states()
    assert page.table.item(0, 7).text() == "PENDING"


def test_run_marks_rows_done(window: UnifiedWindow, qtbot: QtBot) -> None:
    page = window.operation_page
    page.load_sample()
    _connect(window, qtbot)
    page.runner.options.dry_run = True
    page.set_checks(True)  # pre-run checklist covered by its own tests
    assert page.btn_auto.isEnabled()
    page.btn_auto.click()
    finished: list[bool] = []
    page.runner.finished.connect(lambda ok, _m: finished.append(ok))
    qtbot.waitUntil(lambda: bool(finished), timeout=60000)
    assert finished == [True], page.log_view.toPlainText()
    assert "4 / 4 đã gắp" in page.table_header.text()
    assert page.table.item(3, 7).text() == "DONE"


def test_start_locked_by_checklist(window: UnifiedWindow) -> None:
    page = window.operation_page
    page.set_checks(False, "chưa home")
    assert not page.btn_auto.isEnabled()
    assert "chưa home" in page.btn_auto.toolTip()


def test_map_click_moves_head(window: UnifiedWindow, qtbot: QtBot) -> None:
    page = window.operation_page
    assert not page.move_to_point(20.0, 20.0)  # not connected
    _connect(window, qtbot)
    assert page.move_to_point(20.0, 30.0)
    qtbot.waitUntil(lambda: abs(float(page.dro["Y"].text()) - 30.0) < 0.05, timeout=30000)
    assert page.canvas.head == pytest.approx((20.0, 30.0), abs=0.05)


def test_log_export_and_estop(window: UnifiedWindow, tmp_path: Path, qtbot: QtBot) -> None:
    page = window.operation_page
    page.log("i", "xin chào")
    out = page.export_log(tmp_path / "log.txt")
    assert "xin chào" in out.read_text(encoding="utf-8")
    page.btn_estop.click()
    qtbot.waitUntil(lambda: "ESTOP" in page.badge.text(), timeout=5000)


def test_camera_mode_header(window: UnifiedWindow) -> None:
    page = window.operation_page
    page.set_camera_mode("UP CAM")
    assert "UP CAM" in page.map_header.text()
    assert page.btn_cam_up.property("active") == "true"
