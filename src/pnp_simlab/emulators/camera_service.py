"""Camera service: PNG frames for the HTTP camera endpoints."""
from __future__ import annotations

from collections.abc import Callable

import cv2

from pnp_simlab.engine.world import World
from pnp_simlab.render.camera_render import CameraRenderer
from pnp_simlab.render.camera_render3d import CameraRenderer3D

FrameProvider = Callable[[str], bytes | None]


class CameraService:
    """Produces PNG frames; a lost camera yields None so HTTP answers 503."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.renderer = CameraRenderer(world)
        self.renderer3d = (
            CameraRenderer3D(world) if world.layout.camera_render == "3d" else None
        )

    def frame(self, camera_id: str) -> bytes | None:
        """PNG bytes of one camera, or None when the camera is unavailable."""
        if self.world.camera_faults.get(camera_id) == "camera_lost":
            return None
        if camera_id not in ("top", "bottom"):
            return None
        if self.renderer3d is not None:
            image = (
                self.renderer3d.render_top()
                if camera_id == "top"
                else self.renderer3d.render_bottom()
            )
        elif camera_id == "top":
            image = self.renderer.render_top()
        else:
            image = self.renderer.render_bottom()
        ok, buffer = cv2.imencode(".png", image)
        if not ok:
            return None
        return buffer.tobytes()


def make_frame_provider(context: object) -> FrameProvider:
    """Frame provider that rebuilds the camera service when the world changes.

    ``context`` is a SimContext; it is typed loosely to keep the import
    direction emulators -> servers out of the module graph.
    """
    cache: dict[str, object] = {}

    def provider(camera_id: str) -> bytes | None:
        world = context.world  # type: ignore[attr-defined]
        if cache.get("world") is not world:
            cache["world"] = world
            cache["service"] = CameraService(world)
        service = cache["service"]
        assert isinstance(service, CameraService)
        return service.frame(camera_id)

    return provider
