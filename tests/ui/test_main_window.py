"""Tests for the main window shell."""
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
from pnp_studio.ui.main_window import MainWindow


def make_config() -> MachineConfig:
    resource = importlib.resources.files("pnp_studio.config").joinpath("default_machine.yaml")
    return MachineConfig.model_validate(yaml.safe_load(resource.read_text(encoding="utf-8")))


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


def test_sidebar_has_ten_items(window: MainWindow) -> None:
    assert window.sidebar.count() == 10


def test_estop_button_calls_controller(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[bool] = []
    monkeypatch.setattr(window._controller, "estop", lambda: calls.append(True))
    window.estop_button.click()
    assert calls == [True]


def test_state_event_updates_status_bar(qtbot: QtBot) -> None:
    cfg = make_config()
    bus = EventBus()
    controller = MachineController(SimMotionDriver(cfg), cfg, bus)
    controller.start()
    win = MainWindow(controller, bus, cfg)
    qtbot.addWidget(win)
    try:
        bus.publish("machine.state", {"state": "IDLE"})
        assert "IDLE" in win.state_label.text()
    finally:
        controller.stop()
        win.close()
