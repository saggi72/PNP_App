"""HTTP server: camera frames, debug state and test control endpoints."""
from __future__ import annotations

import json
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import numpy as np

from pnp_simlab.engine.faults import FaultKind
from pnp_simlab.model.components import CameraBase
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext

FrameProvider = Callable[[str], bytes | None]


class HttpServer:
    """Threaded HTTP server exposing camera, debug and control endpoints."""

    def __init__(
        self,
        context: SimContext,
        host: str = "127.0.0.1",
        port: int = 8765,
        frame_provider: FrameProvider | None = None,
    ) -> None:
        self.context = context
        self.host = host
        self.port = port
        self.frame_provider = frame_provider
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start serving in a background thread."""
        handler = _make_handler(self)
        self._server = ThreadingHTTPServer((self.host, self.port), handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True, name="simlab-http")
        self._thread.start()

    def stop(self) -> None:
        """Stop serving and close the port."""
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    def debug_state(self) -> dict[str, Any]:
        """Full simulation truth; for tests only, the app must not use it."""
        world = self.context.world
        return {
            "sim_time": world.clock.sim_time,
            "homed": world.homed,
            "estop": world.estop,
            "axes": world.get_position(),
            "actuators": dict(world.actuators),
            "nozzles": {
                nozzle_id: {
                    "part": None
                    if nozzle.part is None
                    else {
                        "part_code": nozzle.part.part_code,
                        "x_mm": nozzle.part.x_mm,
                        "y_mm": nozzle.part.y_mm,
                        "rotation_deg": nozzle.part.rotation_deg,
                        "standing": nozzle.part.standing,
                    }
                }
                for nozzle_id, nozzle in world.nozzles.items()
            },
            "feeders": {
                feeder_id: {
                    "count": feeder.count,
                    "jammed": feeder.jammed,
                    "part_code": feeder.part_code,
                    "package": feeder.package,
                }
                for feeder_id, feeder in world.feeders.items()
            },
            "placements": [
                {
                    "ref": placement.ref,
                    "part_code": placement.part_code,
                    "target_x_mm": placement.target_x_mm,
                    "target_y_mm": placement.target_y_mm,
                    "actual_x_mm": placement.actual_x_mm,
                    "actual_y_mm": placement.actual_y_mm,
                    "error_mm": placement.error_mm,
                    "standing": placement.standing,
                    "sim_time": placement.sim_time,
                }
                for placement in world.placements
            ],
        }

    def camera_info(self, camera_id: str) -> dict[str, Any]:
        """Resolution and scale of one camera."""
        camera = self._camera(camera_id)
        return {
            "width": camera.width_px,
            "height": camera.height_px,
            "um_per_px": camera.um_per_px,
        }

    def camera_frame(self, camera_id: str) -> bytes | None:
        """PNG frame of one camera, or None when the camera is unavailable."""
        if self.frame_provider is None:
            return None
        return self.frame_provider(camera_id)

    def control(self, action: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Run one /control action from an automated test."""
        world = self.context.world
        if action == "pause":
            world.clock.pause()
            return {"ok": True, "paused": True}
        if action == "start":
            world.clock.resume()
            return {"ok": True, "paused": False}
        if action == "step":
            dt_s = float(payload.get("dt_s", 0.01))
            world.clock.step(dt_s)
            world.update()
            world.update_pressures(dt_s)
            return {"ok": True, "sim_time": world.clock.sim_time}
        if action == "speed":
            world.clock.set_speed(float(payload["value"]))
            return {"ok": True, "speed": world.clock.speed}
        if action == "seed":
            seed = int(payload["value"])
            world.rng = np.random.default_rng(seed)
            return {"ok": True, "seed": seed}
        if action == "fault":
            if world.faults is None:
                raise ValueError("no fault manager")
            world.faults.trigger(
                FaultKind(payload["kind"]),
                target=str(payload.get("target", "")),
                value=float(payload.get("value", 0.0)),
            )
            return {"ok": True}
        if action == "reset":
            world.reset()
            return {"ok": True}
        if action == "load":
            if "path" in payload:
                layout = Layout.load(payload["path"])
            elif "layout" in payload:
                layout = Layout.model_validate(payload["layout"])
            else:
                raise ValueError("load needs 'path' or 'layout'")
            self.context.load(layout)
            return {"ok": True, "name": layout.name}
        raise ValueError(f"unknown control action {action!r}")

    def _camera(self, camera_id: str) -> CameraBase:
        kind = f"camera_{camera_id}"
        camera = self.context.layout.first(kind)
        if not isinstance(camera, CameraBase):
            raise KeyError(f"unknown camera {camera_id!r}")
        return camera


def _make_handler(server: HttpServer) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/debug/state":
                self._send_json(server.debug_state())
                return
            parts = self.path.strip("/").split("/")
            if len(parts) == 3 and parts[0] == "camera":
                camera_id = parts[1]
                try:
                    if parts[2] == "info":
                        self._send_json(server.camera_info(camera_id))
                        return
                    if parts[2] == "frame.png":
                        frame = server.camera_frame(camera_id)
                        if frame is None:
                            self._send_error_json(503, "camera unavailable")
                            return
                        self._send_bytes(frame, "image/png")
                        return
                except KeyError as exc:
                    self._send_error_json(404, str(exc))
                    return
            self._send_error_json(404, "not found")

        def do_POST(self) -> None:
            if not self.path.startswith("/control/"):
                self._send_error_json(404, "not found")
                return
            action = self.path[len("/control/") :]
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(body.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._send_error_json(400, "invalid JSON")
                return
            try:
                result = server.control(action, payload)
            except (KeyError, ValueError) as exc:
                self._send_error_json(400, str(exc))
                return
            self._send_json(result)

        def _send_json(self, data: dict[str, Any]) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_bytes(self, body: bytes, content_type: str) -> None:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _send_error_json(self, status: int, message: str) -> None:
            body = json.dumps({"error": message}).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:
            return

    return Handler
