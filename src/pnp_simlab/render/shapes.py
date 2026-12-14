"""Drawing helpers for the camera renderer."""
from __future__ import annotations

import cv2
import numpy as np

from pnp_simlab.model.components import CameraBase


def world_to_pixel(
    camera: CameraBase,
    center_x_mm: float,
    center_y_mm: float,
    x_mm: float,
    y_mm: float,
) -> tuple[int, int]:
    """Map a world point to a pixel; the camera centre is the image centre."""
    scale = 1000.0 / camera.um_per_px
    dx = (x_mm - center_x_mm) * scale
    dy = (y_mm - center_y_mm) * scale
    if camera.distortion_k1 != 0.0:
        nx = dx / (camera.width_px / 2.0)
        ny = dy / (camera.height_px / 2.0)
        factor = 1.0 + camera.distortion_k1 * (nx * nx + ny * ny)
        dx *= factor
        dy *= factor
    return (
        round(camera.width_px / 2.0 + dx),
        round(camera.height_px / 2.0 + dy),
    )


def draw_rect_mm(
    image: np.ndarray,
    camera: CameraBase,
    center: tuple[float, float],
    x0_mm: float,
    y0_mm: float,
    x1_mm: float,
    y1_mm: float,
    color: tuple[int, int, int],
) -> None:
    """Draw a filled rectangle given in world millimetres."""
    p0 = world_to_pixel(camera, center[0], center[1], x0_mm, y0_mm)
    p1 = world_to_pixel(camera, center[0], center[1], x1_mm, y1_mm)
    cv2.rectangle(image, p0, p1, color, -1)


def draw_circle_mm(
    image: np.ndarray,
    camera: CameraBase,
    center: tuple[float, float],
    x_mm: float,
    y_mm: float,
    radius_mm: float,
    color: tuple[int, int, int],
) -> None:
    """Draw a filled circle given in world millimetres."""
    scale = 1000.0 / camera.um_per_px
    point = world_to_pixel(camera, center[0], center[1], x_mm, y_mm)
    cv2.circle(image, point, max(round(radius_mm * scale), 1), color, -1)
