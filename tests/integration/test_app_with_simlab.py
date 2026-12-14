"""Integration: the app's MachineController drives SimLab over a socket."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

import pytest

from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.http_server import HttpServer
from pnp_simlab.servers.line_server import LineServer, SimContext
from pnp_studio.core.errors import PnpError
from pnp_studio.core.events import EventBus
from pnp_studio.core.state_machine import MachineState
from pnp_studio.hal.gcode_driver import GcodeMotionDriver
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.transport.serial_transport import SerialTransport


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def test_app_controller_drives_simlab(base_layout: Layout) -> None:
    context = SimContext(base_layout)
    line = LineServer(context, port=0, headless=True)
    http = HttpServer(context, port=0)
    line.start()
    http.start()
    try:
        cfg = layout_to_config(base_layout)
        cfg.motion.port = f"socket://127.0.0.1:{line.port}"
        driver = GcodeMotionDriver(SerialTransport(cfg.motion.port, cfg.motion.baud), cfg)
        controller = MachineController(driver, cfg, EventBus())
        controller.start()
        try:
            controller.connect().result(timeout=15)
            controller.home().result(timeout=15)
            controller.move_to({"X": 100.0, "Y": 50.0}).result(timeout=15)
            position = driver.get_position()
            state = get_json(f"http://127.0.0.1:{http.port}/debug/state")
            for axis, value in position.items():
                assert state["axes"][axis] == pytest.approx(value, abs=0.01)
            assert state["axes"]["X"] == pytest.approx(100.0, abs=0.1)
            assert state["axes"]["Y"] == pytest.approx(50.0, abs=0.1)
            assert state["homed"]
        finally:
            controller.stop()
    finally:
        http.stop()
        line.stop()


def test_debug_state_and_control_endpoints(base_layout: Layout) -> None:
    context = SimContext(base_layout)
    line = LineServer(context, port=0, headless=True)
    http = HttpServer(context, port=0)
    line.start()
    http.start()
    try:
        state = get_json(f"http://127.0.0.1:{http.port}/debug/state")
        assert set(state["axes"]) == {"X", "Y", "Z1", "Z2", "A", "B"}
        assert "f1" in state["feeders"]
        info = get_json(f"http://127.0.0.1:{http.port}/camera/top/info")
        assert info["width"] == 1280
        assert info["um_per_px"] == pytest.approx(10.0)
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(f"http://127.0.0.1:{http.port}/camera/top/frame.png", timeout=5)
        assert excinfo.value.code == 503
        request = urllib.request.Request(
            f"http://127.0.0.1:{http.port}/control/pause",
            data=b"{}",
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            assert json.loads(response.read())["paused"] is True
        request = urllib.request.Request(
            f"http://127.0.0.1:{http.port}/control/fault",
            data=json.dumps({"kind": "feeder_jam", "target": "f1"}).encode("utf-8"),
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            assert json.loads(response.read())["ok"] is True
        assert context.world.feeders["f1"].jammed
    finally:
        http.stop()
        line.stop()


def test_app_auto_reconnects_when_simlab_returns(base_layout: Layout) -> None:
    context = SimContext(base_layout)
    line = LineServer(context, port=0, headless=True)
    line.start()
    port = line.port
    cfg = layout_to_config(base_layout)
    cfg.motion.port = f"socket://127.0.0.1:{port}"
    cfg = cfg.model_copy(
        update={"motion": cfg.motion.model_copy(update={"reconnect_interval_s": 0.1})}
    )
    driver = GcodeMotionDriver(SerialTransport(cfg.motion.port, cfg.motion.baud), cfg)
    controller = MachineController(driver, cfg, EventBus())
    controller.start()
    try:
        controller.connect().result(timeout=15)
        controller.home().result(timeout=15)
        line.stop()
        time.sleep(0.2)
        with pytest.raises(PnpError):
            controller.jog("X", 1.0).result(timeout=15)
        assert controller.state is MachineState.ERROR
        line = LineServer(context, port=port, headless=True)
        line.start()
        deadline = time.monotonic() + 15.0
        while controller.state is not MachineState.CONNECTED and time.monotonic() < deadline:
            time.sleep(0.05)
        assert controller.state is MachineState.CONNECTED
    finally:
        controller.stop()
        line.stop()
