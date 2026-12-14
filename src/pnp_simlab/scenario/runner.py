"""Scenario runner: drives the app controller and the engine through a scenario."""
from __future__ import annotations

import socket
from pathlib import Path

import numpy as np

from pnp_simlab.emulators.feeder_bus import FeederBus, FeederBusServer
from pnp_simlab.engine.faults import FaultKind, FaultManager, FaultSpec, TriggerMode
from pnp_simlab.engine.pickplace import PickPlaceEngine
from pnp_simlab.engine.world import World
from pnp_simlab.model.components import PcbTable
from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.model.layout import Layout
from pnp_simlab.scenario.report import write_report
from pnp_simlab.scenario.scenario import Scenario, ScenarioResult
from pnp_simlab.servers.http_server import HttpServer
from pnp_simlab.servers.line_server import LineServer, SimContext
from pnp_studio.core.errors import PnpError
from pnp_studio.core.events import TOPIC_MACHINE_ERROR, EventBus
from pnp_studio.hal.gcode_driver import GcodeMotionDriver
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.transport.serial_transport import SerialTransport

COMMAND_TIMEOUT_S = 20.0


class FeederClient:
    """Minimal FSIM v0 client used by the runner."""

    def __init__(self, port: int) -> None:
        self._socket = socket.create_connection(("127.0.0.1", port), timeout=5.0)
        self._buffer = b""

    def command(self, line: str) -> list[str]:
        """Send one command and read until 'ok' or 'error'."""
        self._socket.sendall((line + "\n").encode("utf-8"))
        replies: list[str] = []
        while True:
            while b"\n" not in self._buffer:
                chunk = self._socket.recv(1024)
                if not chunk:
                    return replies
                self._buffer += chunk
            raw, self._buffer = self._buffer.split(b"\n", 1)
            text = raw.decode("utf-8")
            replies.append(text)
            if text == "ok" or text.startswith("error"):
                return replies

    def close(self) -> None:
        self._socket.close()


def run_scenario(scenario: Scenario, base_dir: Path) -> ScenarioResult:
    """Run one scenario end to end and evaluate its expectations."""
    layout = Layout.load((base_dir / scenario.layout).resolve())
    context = SimContext(layout)
    line = LineServer(context, port=0, headless=True)
    feeder = FeederBusServer(FeederBus(context.world), port=0)
    http = HttpServer(context, port=0)
    line.start()
    feeder.start()
    http.start()
    app_errors: list[str] = []
    feeder_errors: list[str] = []
    try:
        world = context.world
        world.clock.set_speed(scenario.speed)
        world.rng = np.random.default_rng(scenario.seed)
        _schedule_faults(context.faults, scenario)
        cfg = layout_to_config(layout)
        cfg.motion.port = f"socket://127.0.0.1:{line.port}"
        bus = EventBus()
        bus.subscribe(TOPIC_MACHINE_ERROR, lambda payload: app_errors.append(str(payload.get("code"))))
        driver = GcodeMotionDriver(SerialTransport(cfg.motion.port, cfg.motion.baud), cfg)
        controller = MachineController(driver, cfg, bus)
        controller.start()
        client = FeederClient(feeder.port)
        try:
            controller.connect().result(timeout=COMMAND_TIMEOUT_S)
            controller.home().result(timeout=COMMAND_TIMEOUT_S)
            _run_placements(scenario, layout, world, controller, client, feeder_errors)
        except PnpError as exc:
            app_errors.append(exc.code.value)
        finally:
            controller.stop()
            client.close()
        return _evaluate(scenario, world, app_errors, feeder_errors)
    finally:
        http.stop()
        feeder.stop()
        line.stop()


def _schedule_faults(manager: FaultManager, scenario: Scenario) -> None:
    for model in scenario.faults:
        manager.add(
            FaultSpec(
                kind=FaultKind(model.kind),
                mode=TriggerMode(model.mode),
                at_time_s=model.at_time_s,
                after_picks=model.after_picks,
                probability=model.probability,
                target=model.target,
                value=model.value,
            )
        )


def _run_placements(
    scenario: Scenario,
    layout: Layout,
    world: World,
    controller: MachineController,
    client: FeederClient,
    feeder_errors: list[str],
) -> None:
    table = layout.first("pcb_table")
    if not isinstance(table, PcbTable):
        return
    feeder_state = next(iter(world.feeders.values()), None)
    if feeder_state is None:
        return
    engine = PickPlaceEngine(world)
    nozzle = world.nozzles["n1"]
    safe_z = world.cfg.safe_z_mm
    z_min = world.cfg.axis(nozzle.z_axis).soft_min_mm
    board_x0 = table.x_mm + (table.footprint_x_mm - table.board_width_mm) / 2.0
    board_y0 = table.y_mm + (table.footprint_y_mm - table.board_height_mm) / 2.0
    for placement in table.placements[: scenario.max_placements]:
        replies = client.command(f"FEED {feeder_state.slot} {feeder_state.pitch_mm:g}")
        errors = [reply for reply in replies if reply.startswith("error")]
        if errors:
            feeder_errors.extend(errors)
            continue
        controller.move_to(
            {
                "X": feeder_state.pickup_x_mm - nozzle.offset_x_mm,
                "Y": feeder_state.pickup_y_mm - nozzle.offset_y_mm,
            }
        ).result(timeout=COMMAND_TIMEOUT_S)
        controller.move_to({nozzle.z_axis: z_min}).result(timeout=COMMAND_TIMEOUT_S)
        controller.set_actuator(nozzle.vacuum_actuator, True).result(timeout=COMMAND_TIMEOUT_S)
        pick = engine.pick(nozzle.id, feeder_state.id)
        controller.move_to({nozzle.z_axis: safe_z}).result(timeout=COMMAND_TIMEOUT_S)
        if not pick.ok:
            controller.set_actuator(nozzle.vacuum_actuator, False).result(
                timeout=COMMAND_TIMEOUT_S
            )
            continue
        target_x = board_x0 + placement.x_mm
        target_y = board_y0 + placement.y_mm
        controller.move_to(
            {"X": target_x - nozzle.offset_x_mm, "Y": target_y - nozzle.offset_y_mm}
        ).result(timeout=COMMAND_TIMEOUT_S)
        controller.move_to({nozzle.z_axis: z_min}).result(timeout=COMMAND_TIMEOUT_S)
        engine.place(nozzle.id, target_x, target_y, ref=placement.ref)
        controller.set_actuator(nozzle.vacuum_actuator, False).result(timeout=COMMAND_TIMEOUT_S)
        controller.move_to({nozzle.z_axis: safe_z}).result(timeout=COMMAND_TIMEOUT_S)


def _evaluate(
    scenario: Scenario,
    world: World,
    app_errors: list[str],
    feeder_errors: list[str],
) -> ScenarioResult:
    placements = world.placements
    max_error = max((placement.error_mm for placement in placements), default=0.0)
    checks: list[tuple[str, bool, str]] = []
    expected = scenario.expectations
    checks.append(
        (
            "Số lần đặt tối thiểu",
            len(placements) >= expected.min_placements,
            f"{len(placements)} >= {expected.min_placements}",
        )
    )
    checks.append(
        (
            "Sai số lớn nhất",
            max_error <= expected.max_error_mm,
            f"{max_error:.4f} mm <= {expected.max_error_mm} mm",
        )
    )
    for code in expected.app_error_codes:
        checks.append(
            (
                f"Mã lỗi app {code}",
                code in app_errors,
                f"nhận: {app_errors or 'không có'}",
            )
        )
    for error in expected.feeder_errors:
        checks.append(
            (
                f"Lỗi feeder {error}",
                error in feeder_errors,
                f"nhận: {feeder_errors or 'không có'}",
            )
        )
    return ScenarioResult(
        name=scenario.name,
        passed=all(ok for _, ok, _ in checks),
        checks=checks,
        placements=len(placements),
        max_error_mm=max_error,
        app_errors=app_errors,
        feeder_errors=feeder_errors,
        events=list(world.events.events),
    )


def run_scenario_file(path: str, report_dir: str | None) -> int:
    """CLI entry: run a scenario file, write the report and return the exit code."""
    scenario_path = Path(path).resolve()
    scenario = Scenario.load(scenario_path)
    result = run_scenario(scenario, scenario_path.parent)
    if report_dir is not None:
        markdown, json_path = write_report(result, Path(report_dir))
        print(f"Báo cáo: {markdown}")
        print(f"JSON:    {json_path}")
    status = "ĐẠT" if result.passed else "KHÔNG ĐẠT"
    print(f"Kịch bản {result.name}: {status}")
    for name, ok, detail in result.checks:
        print(f"  [{'x' if ok else ' '}] {name}: {detail}")
    return 0 if result.passed else 1
