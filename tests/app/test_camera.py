"""Camera sources, fiducial blob detection, live view and camera fiducial scan."""
from __future__ import annotations

import numpy as np
import pytest
from pytestqt.qtbot import QtBot

from pnp_app.camera import (
    CameraError,
    SimLabCamera,
    StillCamera,
    UsbCamera,
    find_bright_blob,
    make_source,
)
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.config.profile import example_gcode_profile


def _image_with_dot(x: int, y: int, size: tuple[int, int] = (120, 160)) -> np.ndarray:
    image = np.full((*size, 3), 30, dtype=np.uint8)
    image[y - 2 : y + 3, x - 2 : x + 3] = 255
    return image


def test_blob_offset_in_mm() -> None:
    blob = find_bright_blob(_image_with_dot(100, 40), um_per_px=50.0)
    assert blob is not None
    assert (blob.px, blob.py) == pytest.approx((100.0, 40.0))
    assert blob.dx_mm == pytest.approx((100 - 80) * 0.05)
    assert blob.dy_mm == pytest.approx((40 - 60) * 0.05)
    assert find_bright_blob(np.zeros((10, 10, 3), dtype=np.uint8), 10.0) is None
    assert find_bright_blob(np.zeros((10, 10), dtype=np.uint8), 10.0) is None


def test_sources(base_layout: Layout) -> None:
    still = StillCamera({"top": _image_with_dot(10, 10)})
    assert still.grab("top").shape == (120, 160, 3)
    with pytest.raises(CameraError):
        still.grab("bottom")
    context = SimContext(base_layout)
    sim = SimLabCamera(context)
    frame = sim.grab("top")
    assert frame.ndim == 3 and frame.dtype == np.uint8
    with pytest.raises(CameraError):
        sim.grab("side")
    usb = UsbCamera({"top": -1})
    with pytest.raises(CameraError, match="không khai báo"):
        usb.grab("top")
    profile = example_gcode_profile()
    assert make_source(profile, context) is None
    profile.camera.top_usb_index = 0
    assert isinstance(make_source(profile, context), UsbCamera)


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    main._confirm = lambda *_a: True  # type: ignore[method-assign]
    main.operation_page.confirm = lambda *_a: True
    yield main
    main.close()


def test_live_view_runs_off_the_ui_thread(window: UnifiedWindow, qtbot: QtBot) -> None:
    page = window.operation_page
    page.set_camera_source(StillCamera({"top": _image_with_dot(50, 50)}))
    assert page.btn_camera_live.isEnabled()
    page.btn_camera_live.setChecked(True)
    qtbot.waitUntil(lambda: page.last_frame is not None, timeout=5000)
    assert page.map_stack.currentWidget() is page.camera_label
    assert page.last_frame.width() == 160
    page.btn_camera_live.setChecked(False)
    assert page._camera_thread is None
    assert page.map_stack.currentWidget() is page.canvas


def test_camera_error_is_shown(window: UnifiedWindow, qtbot: QtBot) -> None:
    page = window.operation_page
    page.set_camera_source(StillCamera({}))
    page.start_camera()
    qtbot.waitUntil(lambda: "Không có ảnh" in page.camera_label.text(), timeout=5000)
    page.stop_camera()


def test_no_camera_disables_live_view(window: UnifiedWindow) -> None:
    page = window.operation_page
    page.set_camera_source(None)
    assert not page.btn_camera_live.isEnabled()
    assert not page.start_camera()


def test_camera_scan_fills_alignment_table(window: UnifiedWindow, qtbot: QtBot) -> None:
    page = window.operation_page
    assert isinstance(page.camera_source, SimLabCamera)  # SimLab profile
    page.camera_source = StillCamera({"top": _image_with_dot(90, 60)}, um_per_px=100.0)
    page.btn_connect.click()
    qtbot.waitUntil(lambda: page.btn_connect.text() == "Ngắt kết nối", timeout=5000)
    page.home()
    qtbot.waitUntil(lambda: page.jog_buttons["X+"].isEnabled(), timeout=10000)
    points = page.fiducials()
    assert points
    assert page.scan_fiducial()
    qtbot.waitUntil(lambda: "Quét fiducial xong" in page.log_view.toPlainText(), timeout=30000)
    design, measured = window.job_page.fiducial_pairs()
    assert design[0] == pytest.approx(points[0], abs=1e-3)
    assert measured[0][0] == pytest.approx(points[0][0] + 1.0, abs=1e-3)  # 10 px * 0.1 mm
    assert measured[0][1] == pytest.approx(points[0][1], abs=1e-3)
