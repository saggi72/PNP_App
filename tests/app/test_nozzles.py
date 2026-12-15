"""Nozzle tips: package fit, change procedure through the controller, change log, job check."""
from __future__ import annotations

from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.machine_tools import MachineTools, load_tools, save_tools
from pnp_app.nozzles import (
    ChangePlan,
    append_change,
    best_tip,
    read_changes,
    tip_fits,
    unfit_packages,
)
from pnp_app.ui.tools_page import ToolsPage
from pnp_studio.config.profile import NozzleTip, default_tips, example_gcode_profile
from pnp_studio.core.events import EventBus
from pnp_studio.hal.gcode_driver import GcodeMotionDriver
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.testing.fake_firmware import FakeFirmware
from pnp_studio.transport.loopback import LoopbackTransport

TIPS = default_tips()


def test_fit_rules() -> None:
    small, medium, large = TIPS
    assert tip_fits(small, "0402") and not tip_fits(small, "SOIC8")
    assert tip_fits(large, "soic8")  # case-insensitive glob
    assert tip_fits(NozzleTip(id="any"), "whatever")
    assert unfit_packages(small, ["0603", "SOT23", "0402"]) == ["SOT23"]
    assert unfit_packages(None, ["X"]) == []
    assert best_tip(TIPS, "0603") is small
    assert best_tip(TIPS, "SOT23") is medium
    assert best_tip(TIPS, "BGA") is None


def test_change_plan_and_log(tmp_path: Path) -> None:
    plan = ChangePlan(["Thay nozzle", "Home"])
    targets = plan.resolve({"Thay nozzle": {"X": 1.0, "Y": 2.0}, "Home": {"X": 0.0, "Y": 0.0}})
    assert [name for name, _ in targets] == ["Thay nozzle", "Home"]
    with pytest.raises(ValueError, match="Thiếu|Chưa lưu"):
        ChangePlan(["Không có"]).resolve({})
    path = tmp_path / "log.csv"
    append_change("Máy", "N1", "N08", "N14", "An", path=path)
    append_change("Máy", "N1", "N14", "N24", path=path)
    rows = read_changes(path)
    assert [row["new_tip"] for row in rows] == ["N14", "N24"]
    assert rows[0]["operator"] == "An"


def test_tools_file_keeps_mounted_tip(tmp_path: Path) -> None:
    path = tmp_path / "t.yaml"
    save_tools("x", MachineTools({}, {}, mounted={"N1": "N14"}, change_steps=["A", "B"]), path)
    tools = load_tools("x", path)
    assert tools.mounted == {"N1": "N14"} and tools.change_steps == ["A", "B"]


@pytest.fixture()
def controller() -> MachineController:
    profile = example_gcode_profile()
    cfg = profile.to_machine_config()
    firmware = FakeFirmware("marlin", "".join(a.gcode_letter for a in cfg.axes))
    ctrl = MachineController(GcodeMotionDriver(LoopbackTransport(firmware), cfg, "marlin"), cfg, EventBus())
    ctrl.start()
    ctrl.connect().result(timeout=5)
    ctrl.home().result(timeout=5)
    yield ctrl
    ctrl.stop()


def test_change_tip_moves_and_records(qtbot: QtBot, controller: MachineController) -> None:
    page = ToolsPage(controller, "Máy thật")
    qtbot.addWidget(page)
    page.set_tips(["N1", "N2"], TIPS)
    assert "chưa ghi nhận" in page.mounted_label.text()
    page.tools.positions["Thay nozzle"] = {"X": 20.0, "Y": 30.0}
    page.confirm = lambda *_a: False
    assert not page.change_tip("N14")
    page.confirm = lambda *_a: True
    assert page.change_tip("N14")
    qtbot.waitUntil(lambda: page.tools.mounted.get("N1") == "N14", timeout=10000)
    assert controller.driver.get_position()["X"] == pytest.approx(20.0)
    assert page.mounted_tip("N1") is TIPS[1]
    assert read_changes()[-1]["new_tip"] == "N14"
    assert "N14" in page.mounted_label.text()
    page.detach()


def test_change_tip_without_positions_is_refused(qtbot: QtBot, controller: MachineController) -> None:
    page = ToolsPage(controller, "Máy thật")
    qtbot.addWidget(page)
    page.set_tips(["N1"], TIPS)
    page.tools.change_steps = ["Không có"]
    assert not page.change_tip("N08")
    assert "Chưa lưu" in page.status.text()
    assert page.change_tip("N08", move=False)  # record only
    qtbot.waitUntil(lambda: page.tools.mounted.get("N1") == "N08", timeout=3000)
    page.detach()


def test_job_blocked_when_tip_does_not_fit(
    qtbot: QtBot, base_layout, monkeypatch: pytest.MonkeyPatch  # type: ignore[no-untyped-def]
) -> None:
    import pnp_app.ui.job_page as job_module
    from pnp_app.ui.unified_window import UnifiedWindow

    warnings: list[str] = []
    monkeypatch.setattr(job_module.QMessageBox, "warning", lambda *a: warnings.append(a[2]))
    window = UnifiedWindow(base_layout)
    qtbot.addWidget(window)
    try:
        first = window.profile.nozzles[0].id
        window.tools_page.tools.mounted[first] = "N08"
        window.job_page.add_row("IC1", "f1", "SOIC8", 10.0, 10.0, 0.0)
        window.job_page.unknown_packages = list  # type: ignore[method-assign]
        window.job_page.confirm = lambda *_a: True
        window.job_page.start_job()
        assert not window.job_runner.running()
        assert warnings and "Tip nozzle" in warnings[0] and "SOIC8" in warnings[0]
    finally:
        window.close()
