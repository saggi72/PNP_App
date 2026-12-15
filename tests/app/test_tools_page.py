"""Tests of the console, macros and saved positions (fake firmware, never a real port)."""
from __future__ import annotations

from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.machine_tools import (
    DEFAULT_POSITIONS,
    MachineTools,
    is_dangerous,
    load_tools,
    save_tools,
)
from pnp_app.ui.tools_page import ToolsPage
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout
from pnp_studio.config.profile import example_gcode_profile
from pnp_studio.core.events import EventBus
from pnp_studio.hal.gcode_driver import GcodeMotionDriver
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.testing.fake_firmware import FakeFirmware
from pnp_studio.transport.loopback import LoopbackTransport


@pytest.mark.parametrize(
    ("line", "dangerous"),
    [("G0 X10", True), ("g1 y5", True), ("G28", True), ("$H", True), ("M42 P9 S255", True),
     ("N3 G1 X1*45", True), ("M114", False), ("M115", False), ("?", False), ("G90", False)],
)
def test_is_dangerous(line: str, dangerous: bool) -> None:
    assert is_dangerous(line) is dangerous


def test_tools_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "t.yaml"
    assert load_tools("x", path).positions == DEFAULT_POSITIONS
    save_tools("x", MachineTools({"A": {"X": 1.0, "Y": 2.0}}, {"m": ["M114"]}), path)
    tools = load_tools("x", path)
    assert tools.positions == {"A": {"X": 1.0, "Y": 2.0}}
    assert tools.macros == {"m": ["M114"]}


@pytest.fixture()
def gcode_controller() -> tuple[MachineController, FakeFirmware]:
    profile = example_gcode_profile()
    cfg = profile.to_machine_config()
    firmware = FakeFirmware("marlin", "".join(a.gcode_letter for a in cfg.axes))
    driver = GcodeMotionDriver(LoopbackTransport(firmware), cfg, "marlin")
    controller = MachineController(driver, cfg, EventBus())
    controller.start()
    controller.connect().result(timeout=5)
    yield controller, firmware
    controller.stop()


def test_console_sends_and_logs(qtbot: QtBot, gcode_controller: tuple[MachineController, FakeFirmware]) -> None:
    controller, _firmware = gcode_controller
    page = ToolsPage(controller, "Máy thật")
    qtbot.addWidget(page)
    assert page.input.isEnabled()
    page.input.setText("M114")
    page.send_input()
    qtbot.waitUntil(lambda: "< X:" in page.log.toPlainText(), timeout=3000)
    assert "> M114" in page.log.toPlainText()
    assert page.history == ["M114"]
    page.detach()


def test_dangerous_line_needs_confirmation(
    qtbot: QtBot, gcode_controller: tuple[MachineController, FakeFirmware]
) -> None:
    controller, firmware = gcode_controller
    page = ToolsPage(controller, "Máy thật")
    qtbot.addWidget(page)
    page.confirm = lambda _t, _x: False
    assert not page.send_line("G28")
    assert "G28" not in firmware.received
    page.confirm = lambda _t, _x: True
    assert page.send_line("G28")
    qtbot.waitUntil(lambda: firmware.homed, timeout=3000)
    page.detach()


def test_macro_runs_all_lines(qtbot: QtBot, gcode_controller: tuple[MachineController, FakeFirmware]) -> None:
    controller, firmware = gcode_controller
    page = ToolsPage(controller, "Máy thật")
    qtbot.addWidget(page)
    page.tools.macros["Bơm"] = ["M42 P8 S255", "M114"]
    page.confirm = lambda _t, _x: True
    assert page.run_macro("Bơm")
    qtbot.waitUntil(lambda: "xong" in page.status.text(), timeout=3000)
    assert firmware.pins["8"] == 255
    page.detach()


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_sim_profile_disables_console(window: UnifiedWindow) -> None:
    assert not window.tools_page.input.isEnabled()
    assert "G-code" in window.tools_page.status.text()


def test_teach_and_goto_position(window: UnifiedWindow, qtbot: QtBot) -> None:
    page = window.tools_page
    page.confirm = lambda _t, _x: True
    window.controller.connect()
    qtbot.waitUntil(lambda: window.controller.state.value == "CONNECTED", timeout=5000)
    window.controller.home()
    qtbot.waitUntil(lambda: window.controller.state.value == "IDLE", timeout=10000)
    page.teach("Điểm A", {"X": 30.0, "Y": 40.0, "Z1": 0.0})
    assert load_tools(window.profile.name).positions["Điểm A"] == {"X": 30.0, "Y": 40.0}
    assert page.goto("Điểm A")
    qtbot.waitUntil(lambda: abs(window.driver.get_position()["X"] - 30.0) < 0.5, timeout=10000)
    qtbot.waitUntil(lambda: "Đã tới" in page.status.text(), timeout=5000)
