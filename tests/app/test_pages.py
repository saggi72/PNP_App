"""Tests of the sidebar pages: dashboard, library, feeder, job, run, reports..."""
from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtWidgets import QLabel, QMessageBox
from pytestqt.qtbot import QtBot

from pnp_app.ui.calibration_page import CalibrationPage, calibration_path
from pnp_app.ui.feeder_page import FeederPage
from pnp_app.ui.help_page import HelpPage
from pnp_app.ui.job_page import JobPage, JobRunner
from pnp_app.ui.library_page import LibraryPage, library_path
from pnp_app.ui.maintenance_page import MaintenancePage, maintenance_path
from pnp_app.ui.reports_page import ReportsPage
from pnp_app.ui.run_page import RunPage
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.config.schema import MachineConfig


@pytest.fixture()
def data_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("PNP_STUDIO_HOME", str(tmp_path))
    # The pages confirm saves with a modal box; close it without blocking.
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    return tmp_path


@pytest.fixture()
def cfg(base_layout: Layout) -> MachineConfig:
    return layout_to_config(base_layout)


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_all_sidebar_pages_are_real(window: UnifiedWindow) -> None:
    """Không còn trang 'Sắp có': mọi mục thanh bên là widget thật."""
    assert window.pages.count() == window.sidebar.count() == 13
    for index in range(window.pages.count()):
        assert window.pages.widget(index) is not None


def test_sidebar_width_fits_labels(window: UnifiedWindow) -> None:
    assert window.sidebar.minimumWidth() >= 170


def test_dashboard_updates_state(window: UnifiedWindow, qtbot: QtBot) -> None:
    window.controller.connect()
    qtbot.waitUntil(
        lambda: "Đã kết nối" in window.dashboard_page.state_label.text(), timeout=5000
    )
    assert window.dashboard_page.events.count() >= 1


def test_dashboard_cph_and_error_rate(window: UnifiedWindow, qtbot: QtBot) -> None:
    """CPH và tỉ lệ lỗi tính đúng từ world."""
    from pnp_simlab.engine.world import PlacementResult

    world = window.context.world
    world.clock.advance_by(36.0)
    world.placements.append(
        PlacementResult(
            ref="R1",
            part_code="R0603",
            target_x_mm=10.0,
            target_y_mm=20.0,
            actual_x_mm=10.1,
            actual_y_mm=20.2,
            error_mm=0.22,
            standing=False,
            sim_time=36.0,
        )
    )
    world.events.add(36.0, "error", "mất bước")
    world.events.add(36.0, "pick", "ok")
    # The world clock keeps advancing in real time, so allow a small drift.
    assert window.dashboard_page.cph() == pytest.approx(100.0, rel=0.1)
    assert window.dashboard_page.error_rate() == pytest.approx(0.5)
    window.dashboard_page._update_sim()
    assert "linh kiện/giờ" in window.dashboard_page.cph_label.text()
    assert "50.0" in window.dashboard_page.error_rate_label.text()


def test_library_defaults_and_roundtrip(data_home: Path, qtbot: QtBot) -> None:
    page = LibraryPage()
    qtbot.addWidget(page)
    names = [row[0] for row in page.packages()]
    assert "0603" in names
    page.add_row("TEST", 1.0, 2.0, 0.5)
    page.save()
    assert library_path().is_file()
    page2 = LibraryPage()
    qtbot.addWidget(page2)
    assert ("TEST", 1.0, 2.0, 0.5) in page2.packages()


def test_feeder_page_lists_layout_feeders(base_layout: Layout, qtbot: QtBot) -> None:
    page = FeederPage(SimContext(base_layout))
    qtbot.addWidget(page)
    assert page.table.rowCount() == 1
    assert page.table.item(0, 0).text() == "f1"
    assert "1 feeder" in page.summary.text()


def test_feeder_page_feed_decreases_count(base_layout: Layout, qtbot: QtBot) -> None:
    """Nút Nạp tiến băng một túi: số linh kiện còn lại giảm 1."""
    context = SimContext(base_layout)
    world = context.world
    page = FeederPage(context)
    qtbot.addWidget(page)
    before = world.feeders["f1"].count
    assert page.remaining("f1") == str(before)
    assert page.feed("f1")
    assert world.feeders["f1"].count == before - 1
    assert page.table.item(0, 7).text() == str(before - 1)


def test_maintenance_add_and_roundtrip(data_home: Path, qtbot: QtBot) -> None:
    page = MaintenancePage(SimContext(Layout(name="t")))
    qtbot.addWidget(page)
    page.add_entry("Tra dầu ray X", "lần 1")
    assert page.entries()[0][1] == "Tra dầu ray X"
    page.save()
    assert maintenance_path().is_file()
    page2 = MaintenancePage(SimContext(Layout(name="t")))
    qtbot.addWidget(page2)
    assert page2.entries()[0][1] == "Tra dầu ray X"


def test_maintenance_export_csv(data_home: Path, qtbot: QtBot) -> None:
    """Nhật ký bảo trì xuất được CSV và đọc lại đúng nội dung."""
    page = MaintenancePage(SimContext(Layout(name="t")))
    qtbot.addWidget(page)
    page.add_entry("Thay nozzle 503", "sau 100k linh kiện")
    path = page.export_csv()
    assert path.is_file()
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "Thời điểm,Hành động,Ghi chú"
    assert "Thay nozzle 503" in lines[1]


def test_calibration_roundtrip(data_home: Path, base_layout: Layout, qtbot: QtBot) -> None:
    window = UnifiedWindow(base_layout)
    qtbot.addWidget(window)
    page = CalibrationPage(window.controller, window.context)
    qtbot.addWidget(page)
    page.spins["nozzle1_offset_x_mm"].setValue(1.25)
    page.save()
    assert calibration_path().is_file()
    page2 = CalibrationPage(window.controller, window.context)
    qtbot.addWidget(page2)
    assert page2.values()["nozzle1_offset_x_mm"] == pytest.approx(1.25)


def test_calibration_auto_measure(
    data_home: Path, base_layout: Layout, qtbot: QtBot
) -> None:
    """Đo tự động: đặt đầu máy lên fiducial đầu tiên, bù lệch đo được trong ±2 mm."""
    window = UnifiedWindow(base_layout)
    qtbot.addWidget(window)
    page = CalibrationPage(window.controller, window.context)
    qtbot.addWidget(page)
    world = window.context.world
    # base_layout: bàn (100,100) 250x200, board 200x150 → gốc board (125,125);
    # fiducial đầu tiên (10,10) → tọa độ máy (135,135).
    world.axes["X"] = 135.0
    world.axes["Y"] = 135.0
    result = page.measure_offset()
    assert result is not None
    dx, dy = result
    assert abs(dx) < 2.0
    assert abs(dy) < 2.0


def test_job_steps_resolve_feeder(
    base_layout: Layout, cfg: MachineConfig, qtbot: QtBot
) -> None:
    context = SimContext(base_layout)
    runner = JobRunner(None, context, cfg)  # type: ignore[arg-type]
    page = JobPage(runner, context)
    qtbot.addWidget(page)
    page.add_row("R0603", "f1", "0603", 120.0, 80.0)
    steps = page.steps()
    assert steps[0]["feeder_x"] == pytest.approx(40.0)
    assert steps[0]["feeder_y"] == pytest.approx(340.0)
    assert steps[0]["target_x"] == pytest.approx(120.0)
    assert steps[0]["package"] == "0603"


def test_job_unknown_package_is_reported(
    data_home: Path, base_layout: Layout, cfg: MachineConfig, qtbot: QtBot
) -> None:
    """Package không có trong thư viện bị chặn trước khi chạy job."""
    context = SimContext(base_layout)
    runner = JobRunner(None, context, cfg)  # type: ignore[arg-type]
    page = JobPage(runner, context)
    qtbot.addWidget(page)
    page.add_row("R0603", "f1", "0603", 120.0, 80.0)
    page.add_row("X1", "f1", "KHONG_CO", 130.0, 90.0)
    assert page.unknown_packages() == ["KHONG_CO"]


def test_job_import_csv(
    data_home: Path, base_layout: Layout, cfg: MachineConfig, qtbot: QtBot, tmp_path: Path
) -> None:
    """Nhập job từ CSV: dòng hợp lệ vào bảng, dòng lỗi bị bỏ qua."""
    context = SimContext(base_layout)
    runner = JobRunner(None, context, cfg)  # type: ignore[arg-type]
    page = JobPage(runner, context)
    qtbot.addWidget(page)
    csv_path = tmp_path / "job.csv"
    csv_path.write_text(
        "part_code,feeder_id,package,target_x,target_y,rotation\n"
        "R0603,f1,0603,120,80,0\n"
        "C0402,f1,0402,130,90,90\n"
        "BAD,f1,0603,abc,90,0\n",
        encoding="utf-8",
    )
    loaded, skipped = page.load_csv(csv_path)
    assert loaded == 2
    assert skipped == 1
    assert page.table.rowCount() == 2
    assert page.table.item(0, 0).text() == "R0603"
    assert page.table.item(1, 2).text() == "0402"


def test_run_page_shows_progress(
    base_layout: Layout, cfg: MachineConfig, qtbot: QtBot
) -> None:
    context = SimContext(base_layout)
    runner = JobRunner(None, context, cfg)  # type: ignore[arg-type]
    page = RunPage(runner, lambda: None)
    qtbot.addWidget(page)
    runner.progress.emit(0, 2, "Nhặt R0603")
    assert "1/2" in page.status.text()
    runner.finished.emit(True, "Xong 2 linh kiện")
    assert page.progress.value() == 100


def test_reports_refresh_and_export(
    data_home: Path, base_layout: Layout, qtbot: QtBot
) -> None:
    context = SimContext(base_layout)
    _ = context.world  # the app builds the world at startup
    page = ReportsPage(context)
    qtbot.addWidget(page)
    page.refresh()
    assert "0 linh kiện" in page.summary.text()
    page.export_csv()
    files = list((data_home / "reports").glob("report_*.csv"))
    assert len(files) == 1


def test_reports_cph_chart_has_data(
    data_home: Path, base_layout: Layout, qtbot: QtBot
) -> None:
    """Biểu đồ CPH có dữ liệu khi world đã đặt linh kiện."""
    from pnp_simlab.engine.world import PlacementResult

    context = SimContext(base_layout)
    world = context.world
    world.placements.append(
        PlacementResult(
            ref="R1",
            part_code="R0603",
            target_x_mm=10.0,
            target_y_mm=20.0,
            actual_x_mm=10.1,
            actual_y_mm=20.2,
            error_mm=0.22,
            standing=False,
            sim_time=36.0,
        )
    )
    page = ReportsPage(context)
    qtbot.addWidget(page)
    page.refresh()
    times, values = page.cph_series()
    assert times == [36.0]
    assert values[0] == pytest.approx(100.0)  # 1 linh kiện trong 36 s = 100 CPH
    assert "CPH 100" in page.summary.text()


def test_help_page_has_version(qtbot: QtBot) -> None:
    page = HelpPage()
    qtbot.addWidget(page)
    labels = [child.text() for child in page.findChildren(QLabel)]
    assert any("0.1.0" in text for text in labels)


def test_sidebar_items_have_icons_and_tooltips(window: UnifiedWindow) -> None:
    """Mỗi mục thanh bên có icon và tooltip mô tả — giao diện thân thiện hơn."""
    for index in range(window.sidebar.count()):
        item = window.sidebar.item(index)
        assert not item.icon().isNull()
        assert item.toolTip()


def test_dashboard_open_simlab_switches_page(window: UnifiedWindow) -> None:
    window.dashboard_page.btn_simlab.click()
    assert window.pages.currentWidget() is window.simlab_page


def test_theme_applied(window: UnifiedWindow) -> None:
    """Theme dùng chung được áp cho ứng dụng (stylesheet không rỗng)."""
    from PyQt6.QtWidgets import QApplication

    app = QApplication.instance()
    assert app is not None
    assert "QListWidget#sidebar" in app.styleSheet()
