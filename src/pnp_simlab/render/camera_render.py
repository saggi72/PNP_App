"""OpenCV renderer for the top and bottom cameras.

ASSUMPTION: rendering noise uses its own generator seeded from the layout seed
so that drawing frames never disturbs the machine's random stream.
"""
from __future__ import annotations

import cv2
import numpy as np

from pnp_simlab.engine.world import World
from pnp_simlab.model.components import (
    CameraBase,
    PcbTable,
    TapeFeeder,
)
from pnp_simlab.render.shapes import draw_circle_mm, draw_rect_mm

BOARD_COLOR = (40, 120, 40)
PAD_COLOR = (170, 170, 170)
PART_COLOR = (60, 60, 200)
FIDUCIAL_COLOR = (255, 255, 255)
TAPE_COLOR = (90, 90, 90)
POCKET_COLOR = (140, 140, 140)
TIP_COLOR = (200, 200, 200)
FIDUCIAL_RADIUS_MM = 0.06


class CameraRenderer:
    """Draws the simulated scene as seen by each camera."""

    def __init__(self, world: World) -> None:
        self.world = world
        self._rng = np.random.default_rng(world.layout.seed + 1000)

    def render_top(self) -> np.ndarray:
        """Image of the board, feeders and placed parts around the head."""
        camera = self._camera("top")
        image = np.full((camera.height_px, camera.width_px, 3), 30, dtype=np.uint8)
        center = self._top_center(camera)
        self._draw_board(image, camera, center)
        self._draw_feeders(image, camera, center)
        self._draw_placements(image, camera, center)
        return self._apply_optics(image, camera, "top")

    def render_bottom(self) -> np.ndarray:
        """Image of the nozzle tips and their parts seen from below."""
        camera = self._camera("bottom")
        image = np.full((camera.height_px, camera.width_px, 3), 20, dtype=np.uint8)
        center = (camera.x_mm, camera.y_mm)
        self._draw_nozzles(image, camera, center)
        return self._apply_optics(image, camera, "bottom")

    def _camera(self, camera_id: str) -> CameraBase:
        kind = f"camera_{camera_id}"
        camera = self.world.layout.first(kind)
        if isinstance(camera, CameraBase):
            return camera
        raise KeyError(f"layout has no {kind}")

    def _top_center(self, camera: CameraBase) -> tuple[float, float]:
        return (
            self.world.axes["X"] + camera.mount_offset_x_mm,
            self.world.axes["Y"] + camera.mount_offset_y_mm,
        )

    def _board_origin(self, table: PcbTable) -> tuple[float, float]:
        return (
            table.x_mm + (table.footprint_x_mm - table.board_width_mm) / 2.0,
            table.y_mm + (table.footprint_y_mm - table.board_height_mm) / 2.0,
        )

    def _draw_board(
        self, image: np.ndarray, camera: CameraBase, center: tuple[float, float]
    ) -> None:
        table = self.world.layout.first("pcb_table")
        if not isinstance(table, PcbTable):
            return
        x0, y0 = self._board_origin(table)
        draw_rect_mm(
            image,
            camera,
            center,
            x0,
            y0,
            x0 + table.board_width_mm,
            y0 + table.board_height_mm,
            BOARD_COLOR,
        )
        for fiducial in table.fiducials:
            draw_circle_mm(
                image,
                camera,
                center,
                x0 + fiducial.x_mm,
                y0 + fiducial.y_mm,
                FIDUCIAL_RADIUS_MM,
                FIDUCIAL_COLOR,
            )

    def _draw_feeders(
        self, image: np.ndarray, camera: CameraBase, center: tuple[float, float]
    ) -> None:
        for component in self.world.layout.components:
            if not isinstance(component, TapeFeeder):
                continue
            draw_rect_mm(
                image,
                camera,
                center,
                component.x_mm,
                component.y_mm,
                component.x_mm + component.footprint_x_mm,
                component.y_mm + component.footprint_y_mm,
                TAPE_COLOR,
            )
            pocket_y = component.y_mm + 5.0
            while pocket_y < component.y_mm + component.footprint_y_mm - 5.0:
                draw_rect_mm(
                    image,
                    camera,
                    center,
                    component.x_mm + 5.0,
                    pocket_y,
                    component.x_mm + 15.0,
                    pocket_y + 2.0,
                    POCKET_COLOR,
                )
                pocket_y += float(component.pitch_mm)

    def _draw_placements(
        self, image: np.ndarray, camera: CameraBase, center: tuple[float, float]
    ) -> None:
        table = self.world.layout.first("pcb_table")
        if not isinstance(table, PcbTable):
            return
        x0, y0 = self._board_origin(table)
        for placement in table.placements:
            draw_rect_mm(
                image,
                camera,
                center,
                x0 + placement.x_mm - 0.4,
                y0 + placement.y_mm - 0.2,
                x0 + placement.x_mm + 0.4,
                y0 + placement.y_mm + 0.2,
                PAD_COLOR,
            )
        for result in self.world.placements:
            draw_rect_mm(
                image,
                camera,
                center,
                result.actual_x_mm - 0.4,
                result.actual_y_mm - 0.2,
                result.actual_x_mm + 0.4,
                result.actual_y_mm + 0.2,
                PART_COLOR,
            )

    def _draw_nozzles(
        self, image: np.ndarray, camera: CameraBase, center: tuple[float, float]
    ) -> None:
        for nozzle in self.world.nozzles.values():
            x = self.world.axes["X"] + nozzle.offset_x_mm
            y = self.world.axes["Y"] + nozzle.offset_y_mm
            draw_circle_mm(image, camera, center, x, y, 0.5, TIP_COLOR)
            if nozzle.part is not None:
                draw_rect_mm(
                    image,
                    camera,
                    center,
                    x - 0.6,
                    y - 0.3,
                    x + 0.6,
                    y + 0.3,
                    PART_COLOR,
                )

    def _apply_optics(
        self, image: np.ndarray, camera: CameraBase, camera_id: str
    ) -> np.ndarray:
        faults = self.world.camera_faults
        brightness = camera.brightness
        if faults.get(camera_id) == "camera_brightness":
            brightness *= 1.6
        if brightness != 1.0:
            image = np.clip(image.astype(np.float32) * brightness, 0, 255).astype(np.uint8)
        if camera.noise_sigma > 0.0:
            noise = self._rng.normal(0.0, camera.noise_sigma, image.shape)
            image = np.clip(image.astype(np.float32) + noise, 0, 255).astype(np.uint8)
        if faults.get(camera_id) == "camera_blur":
            image = cv2.GaussianBlur(image, (7, 7), 0)
        return image
