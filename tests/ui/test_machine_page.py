"""Tests for the machine page."""
from __future__ import annotations

import importlib.resources
from collections.abc import Iterator

import pytest
import yaml
from pytestqt.qtbot import QtBot

from pnp_studio.config.schema import MachineConfig
from pnp_studio.core.events import EventBus
from pnp_studio.hal.sim_driver import SimMotionDriver
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.ui.machine_page import MachinePage
from pnp_studio.ui.main_window import MainWindow
from pnp_studio.ui.qt_bridge import QtEventBridge


def make_config() -> MachineConfig:
    resource = importlib.resources.files("pnp_studio.config").joinpath("default_machine.yaml")
    cfg = MachineConfig.model_validate(yaml.safe_load(resource.read_text(encoding="utf-8")))
    return cfg.model_copy(update={"sim": cfg.sim.model_copy(update={"speedup": 1000.0})})


@pytest.fixture()
def window(qtbot: QtBot) -> Iterator[MainWindow]:
    cfg = make_config()
    bus = EventBus()
    controller = MachineController(SimMotionDriver(cfg), cfg, bus)
    controller.start()
    win = MainWindow(controller, bus, cfg)
    qtbot.addWidget(win)
    yield win
    controller.stop()
    win.close()


class PlainDriver:
    """Driver without simulation controls."""

    def connect(self) -> str:
        return "plain"

    def disconnect(self) -> None:
        pass

    def is_connected(self) -> bool:
        return False

    def home(self) -> None:
        pass

    def move(self, targets: dict[str, float], feedrate_mm_s: float) -> None:
        pass

    def wait_motion_done(self, timeout_s: float) -> None:
        pass

    def get_position(self) -> dict[str, float]:
        return {}

    def set_actuator(self, name: str, on: bool) -> None:
        pass

    def read_sensor(self, name: str) -> float:
        return 0.0

    def emergency_stop(self) -> None:
        pass


def test_home_disabled_before_connect(window: MainWindow) -> None:
    assert not window.machine_page.home_button.isEnabled()


def test_connect_home_jog_and_pressure(window: MainWindow, qtbot: QtBot) -> None:
    page = window.machine_page
    page.connect_button.click()
    qtbot.waitUntil(lambda: page.home_button.isEnabled(), timeout=5000)
    page.home_button.click()
    qtbot.waitUntil(lambda: page.jog_buttons[("X", 1)].isEnabled(), timeout=5000)
    page.step_combo.setCurrentIndex(2)
    page.jog_buttons[("X", 1)].click()
    qtbot.waitUntil(lambda: page.position_labels["X"].text() == "X: 1.000", timeout=5000)
    page.actuator_buttons["n1_vac"].click()
    qtbot.waitUntil(
        lambda: "-60.0" in page.pressure_labels["n1_pressure"].text(),
        timeout=5000,
    )


def test_reset_enabled_only_in_error(window: MainWindow) -> None:
    page = window.machine_page
    assert not page.reset_button.isEnabled()
    window._bridge.state_changed.emit("ERROR")
    assert page.reset_button.isEnabled()


def test_estop_clears_actuator_and_pressure_display(window: MainWindow, qtbot: QtBot) -> None:
    page = window.machine_page
    page.connect_button.click()
    qtbot.waitUntil(lambda: page.home_button.isEnabled(), timeout=5000)
    page.actuator_buttons["n1_vac"].click()
    qtbot.waitUntil(lambda: page.actuator_buttons["n1_vac"].isChecked(), timeout=5000)
    window.estop_button.click()
    qtbot.waitUntil(lambda: not page.actuator_buttons["n1_vac"].isChecked(), timeout=5000)
    assert page.pressure_labels["n1_pressure"].text() == "n1_pressure: --"


def test_sim_panel_present_with_sim_driver(window: MainWindow) -> None:
    page = window.machine_page
    assert page.speed_combo is not None
    assert set(page.sim_buttons) == {
        "Mất kết nối",
        "Timeout lệnh",
        "Home thất bại",
        "Hút không đạt",
    }


def test_home_failure_button_leads_to_error_state(
    window: MainWindow, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PyQt6.QtWidgets import QMessageBox

    monkeypatch.setattr(
        QMessageBox, "critical", lambda *args, **kwargs: QMessageBox.StandardButton.Ok
    )
    page = window.machine_page
    page.connect_button.click()
    qtbot.waitUntil(lambda: page.home_button.isEnabled(), timeout=5000)
    page.sim_buttons["Home thất bại"].click()
    page.home_button.click()
    qtbot.waitUntil(lambda: page.reset_button.isEnabled(), timeout=5000)
    assert "E203" in page.log_view.toPlainText()


def test_speed_combo_calls_set_speedup(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    page = window.machine_page
    sim = window._controller.simulation
    assert sim is not None
    calls: list[float] = []
    monkeypatch.setattr(sim, "set_speedup", calls.append)
    page.speed_combo.setCurrentIndex(2)
    assert calls == [100.0]


def test_sim_panel_hidden_without_simulation_controls(qtbot: QtBot) -> None:
    cfg = make_config()
    bus = EventBus()
    controller = MachineController(PlainDriver(), cfg, bus)
    bridge = QtEventBridge(bus)
    page = MachinePage(controller, cfg, bridge)
    qtbot.addWidget(page)
    try:
        assert not hasattr(page, "speed_combo")
    finally:
        controller.stop()
        bridge.close()
