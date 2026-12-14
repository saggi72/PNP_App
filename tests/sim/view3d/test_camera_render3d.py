"""Tests of the V12 3D camera renderer: size and fiducial pixel accuracy."""
from __future__ import annotations

import cv2
import numpy as np

from pnp_simlab.emulators.camera_service import CameraService
from pnp_simlab.model.components import (
    CameraTop,
    Gantry,
    Head,
    PcbTable,
    VacuumPump,
    WorkArea,
)
from pnp_simlab.model.layout import Layout
from pnp_simlab.render.camera_render3d import CameraRenderer3D
from pnp_simlab.servers.line_server import SimContext

FIDUCIAL_BOARD = (150.0, 125.0)
CAMERA_OFFSET = (50.0, 50.0)


def make_layout(camera_render: str = "3d") -> Layout:
    return Layout(
        name="camera3d",
        seed=3,
        camera_render=camera_render,  # type: ignore[arg-type]
        components=[
            WorkArea(id="area", size_x_mm=500.0, size_y_mm=500.0),
            Gantry(id="gantry"),
            Head(id="head", nozzle_count=2),
            CameraTop(
                id="cam_top",
                mount_offset_x_mm=CAMERA_OFFSET[0],
                mount_offset_y_mm=CAMERA_OFFSET[1],
            ),
            PcbTable(
                id="table",
                x_mm=0.0,
                y_mm=0.0,
                board_width_mm=200.0,
                board_height_mm=150.0,
                fiducials=[{"x_mm": FIDUCIAL_BOARD[0], "y_mm": FIDUCIAL_BOARD[1]}],  # type: ignore[list-item]
            ),
            VacuumPump(id="pump"),
        ],
    )


def test_render_size_matches_camera() -> None:
    world = SimContext(make_layout()).world
    renderer = CameraRenderer3D(world)
    image = renderer.render_top()
    assert image.shape == (960, 1280, 3)


def test_service_uses_3d_renderer() -> None:
    world = SimContext(make_layout("3d")).world
    service = CameraService(world)
    assert service.renderer3d is not None
    data = service.frame("top")
    assert data is not None
    decoded = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    assert decoded.shape == (960, 1280, 3)


def test_service_keeps_2d_default() -> None:
    world = SimContext(make_layout("2d")).world
    service = CameraService(world)
    assert service.renderer3d is None


def test_fiducial_center_pixel() -> None:
    world = SimContext(make_layout()).world
    renderer = CameraRenderer3D(world)
    image = renderer.render_top()
    red = image[:, :, 0].astype(int)
    green = image[:, :, 1].astype(int)
    blue = image[:, :, 2].astype(int)
    copper = (red > 110) & (red - blue > 50) & (green > 50) & (green < 190)
    ys, xs = np.nonzero(copper)
    assert len(xs) > 100, "fiducial not visible"
    center_x = float(xs.mean())
    center_y = float(ys.mean())
    camera = world.layout.first("camera_top")
    assert isinstance(camera, CameraTop)
    mm_per_px = camera.um_per_px / 1000.0
    fiducial_world_x = FIDUCIAL_BOARD[0] - 200.0 / 2.0
    fiducial_world_y = FIDUCIAL_BOARD[1] - 150.0 / 2.0
    expected_x = camera.width_px / 2.0 + (fiducial_world_x - CAMERA_OFFSET[0]) / mm_per_px
    expected_y = camera.height_px / 2.0 - (fiducial_world_y - CAMERA_OFFSET[1]) / mm_per_px
    assert abs(center_x - expected_x) <= 2.0, (center_x, expected_x)
    assert abs(center_y - expected_y) <= 2.0, (center_y, expected_y)
