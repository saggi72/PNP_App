"""Tests for the camera renderer and the camera service."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

import cv2
import numpy as np
import pytest

from pnp_simlab.emulators.camera_service import CameraService
from pnp_simlab.engine.world import World
from pnp_simlab.model.components import CameraTop
from pnp_simlab.model.layout import Layout
from pnp_simlab.render.camera_render import CameraRenderer
from pnp_simlab.servers.http_server import HttpServer
from pnp_simlab.servers.line_server import SimContext


def make_world(layout: Layout) -> World:
    return World(layout)


def test_top_image_size(base_layout: Layout) -> None:
    world = make_world(base_layout)
    image = CameraRenderer(world).render_top()
    assert image.shape == (960, 1280, 3)


def test_bottom_image_size(base_layout: Layout) -> None:
    world = make_world(base_layout)
    image = CameraRenderer(world).render_bottom()
    assert image.shape == (960, 1280, 3)


def test_fiducial_centre_pixel(base_layout: Layout) -> None:
    camera = base_layout.first("camera_top")
    assert isinstance(camera, CameraTop)
    camera.noise_sigma = 0.0
    world = make_world(base_layout)
    world.axes["X"] = 135.0
    world.axes["Y"] = 135.0
    image = CameraRenderer(world).render_top()
    mask = np.all(image > 200, axis=2)
    ys, xs = np.nonzero(mask)
    assert len(xs) > 0
    assert xs.mean() == pytest.approx(640.0, abs=1.0)
    assert ys.mean() == pytest.approx(480.0, abs=1.0)


def test_fiducial_offset_pixel(base_layout: Layout) -> None:
    camera = base_layout.first("camera_top")
    assert isinstance(camera, CameraTop)
    camera.noise_sigma = 0.0
    world = make_world(base_layout)
    world.axes["X"] = 130.0
    world.axes["Y"] = 135.0
    image = CameraRenderer(world).render_top()
    mask = np.all(image > 200, axis=2)
    ys, xs = np.nonzero(mask)
    assert xs.mean() == pytest.approx(640.0 + 5.0 * 100.0, abs=1.0)
    assert ys.mean() == pytest.approx(480.0, abs=1.0)


def test_camera_lost_returns_none(base_layout: Layout) -> None:
    world = make_world(base_layout)
    service = CameraService(world)
    assert service.frame("top") is not None
    world.camera_faults["top"] = "camera_lost"
    assert service.frame("top") is None


def test_blur_fault_reduces_detail(base_layout: Layout) -> None:
    camera = base_layout.first("camera_top")
    assert isinstance(camera, CameraTop)
    camera.noise_sigma = 0.0
    world = make_world(base_layout)
    world.axes["X"] = 135.0
    world.axes["Y"] = 135.0
    renderer = CameraRenderer(world)
    sharp = renderer.render_top()
    world.camera_faults["top"] = "camera_blur"
    blurred = renderer.render_top()
    assert cv2.Laplacian(blurred, cv2.CV_64F).var() < cv2.Laplacian(sharp, cv2.CV_64F).var()


def test_brightness_fault_raises_mean(base_layout: Layout) -> None:
    camera = base_layout.first("camera_top")
    assert isinstance(camera, CameraTop)
    camera.noise_sigma = 0.0
    world = make_world(base_layout)
    renderer = CameraRenderer(world)
    normal = renderer.render_top()
    world.camera_faults["top"] = "camera_brightness"
    bright = renderer.render_top()
    assert bright.mean() > normal.mean()


def test_png_roundtrip(base_layout: Layout) -> None:
    world = make_world(base_layout)
    service = CameraService(world)
    data = service.frame("bottom")
    assert data is not None
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert image.shape == (960, 1280, 3)


def test_http_frame_endpoint(base_layout: Layout) -> None:
    context = SimContext(base_layout)
    service = CameraService(context.world)
    http = HttpServer(context, port=0, frame_provider=service.frame)
    http.start()
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{http.port}/camera/top/frame.png", timeout=5
        ) as response:
            assert response.headers["Content-Type"] == "image/png"
            data = response.read()
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        assert image.shape == (960, 1280, 3)
        context.world.camera_faults["top"] = "camera_lost"
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            urllib.request.urlopen(
                f"http://127.0.0.1:{http.port}/camera/top/frame.png", timeout=5
            )
        assert excinfo.value.code == 503
    finally:
        http.stop()


def test_http_camera_info(base_layout: Layout) -> None:
    context = SimContext(base_layout)
    http = HttpServer(context, port=0)
    http.start()
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{http.port}/camera/bottom/info", timeout=5
        ) as response:
            info = json.loads(response.read())
        assert info == {"width": 1280, "height": 960, "um_per_px": 10.0}
    finally:
        http.stop()
