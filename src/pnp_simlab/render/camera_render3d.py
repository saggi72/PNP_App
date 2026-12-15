"""3D camera renderer: off-screen pyvista images for the HTTP camera endpoints.

Selected with ``camera_render: "3d"`` in the layout (default ``"2d"`` keeps the
OpenCV renderer). The virtual camera sits at the machine camera position and
its field of view is derived from the resolution and µm/pixel of the camera.
"""
from __future__ import annotations

import numpy as np
import pyvista as pv

from pnp_simlab.engine.world import World
from pnp_simlab.model.components import CameraBase
from pnp_simlab.view3d.builder import HEAD_Z_MM, build_scene
from pnp_simlab.view3d.materials import get_material

# mặc định — sửa khi cần đúng mặt phẳng lấy nét thật.
BOARD_TOP_Z_MM = 1.6
BOTTOM_FOCAL_HEIGHT_MM = 50.0


class CameraRenderer3D:
    """Renders the 3D scene from the machine cameras."""

    def __init__(self, world: World) -> None:
        self.world = world
        self.graph = build_scene(world.layout)

    def render_top(self) -> np.ndarray:
        """Image from the head camera looking down at the board."""
        camera = self._camera("top")
        if "cam_top" in self.graph:
            position = self.graph.world_matrix("cam_top")[:3, 3]
        else:
            position = np.array([0.0, 0.0, HEAD_Z_MM])
        return self._render(camera, position, BOARD_TOP_Z_MM)

    def render_bottom(self) -> np.ndarray:
        """Image from the fixed camera looking up at the nozzles."""
        camera = self._camera("bottom")
        if "cam_bottom" in self.graph:
            position = self.graph.world_matrix("cam_bottom")[:3, 3]
        else:
            position = np.array([0.0, 0.0, 0.0])
        return self._render(camera, position, position[2] + BOTTOM_FOCAL_HEIGHT_MM)

    def _camera(self, camera_id: str) -> CameraBase:
        kind = f"camera_{camera_id}"
        camera = self.world.layout.first(kind)
        if isinstance(camera, CameraBase):
            return camera
        raise KeyError(f"layout has no {kind}")

    def _render(
        self,
        camera: CameraBase,
        position: np.ndarray,
        focal_z_mm: float,
    ) -> np.ndarray:
        width = camera.width_px
        height = camera.height_px
        mm_per_px = camera.um_per_px / 1000.0
        distance = abs(focal_z_mm - position[2])
        view_angle = 2.0 * np.degrees(
            np.arctan((height * mm_per_px) / 2.0 / max(distance, 1e-3))
        )
        plotter = pv.Plotter(off_screen=True, window_size=[width, height])
        plotter.enable_lightkit()
        for node in self.graph.nodes():
            if not node.meshes or not node.visible:
                continue
            if node.name.startswith("cam_"):
                continue
            world_matrix = self.graph.world_matrix(node.name)
            for mesh, material in node.meshes:
                # Flat colours: PBR metals render too dark under off-screen lights.
                color = get_material(material).color
                actor = plotter.add_mesh(mesh, color=color)
                actor.user_matrix = world_matrix
        plotter.background_color = pv.Color("#101010")
        vtk_camera = plotter.camera
        vtk_camera.position = tuple(position)
        vtk_camera.focal_point = (position[0], position[1], focal_z_mm)
        vtk_camera.up = (0.0, 1.0, 0.0)
        vtk_camera.view_angle = view_angle
        image = plotter.screenshot(return_img=True)
        plotter.close()
        return np.asarray(image)
