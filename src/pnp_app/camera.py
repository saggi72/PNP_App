"""Camera sources for the operation screen and fiducial scan (no Qt).

A source returns BGR ``uint8`` images. SimLab renders the simulated world, a
USB camera goes through OpenCV (imported lazily, with a clear error when it is
missing) and a still image serves tests.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np

CAMERA_IDS = ("top", "bottom")
FIDUCIAL_THRESHOLD = 200


class CameraError(RuntimeError):
    """The camera cannot deliver images (missing driver, unplugged, lost)."""


class CameraSource(Protocol):
    """Anything that can grab a frame from the top or bottom camera."""

    name: str

    def grab(self, camera_id: str) -> np.ndarray:
        """One BGR frame; raises CameraError when unavailable."""
        ...

    def um_per_px(self, camera_id: str) -> float:
        """Image scale in micrometres per pixel."""
        ...

    def close(self) -> None:
        """Release the device."""
        ...


class StillCamera:
    """Fixed images per camera (tests, offline demos)."""

    name = "Ảnh tĩnh"

    def __init__(self, images: dict[str, np.ndarray], um_per_px: float = 20.0) -> None:
        self.images = images
        self._scale = um_per_px

    def grab(self, camera_id: str) -> np.ndarray:
        if camera_id not in self.images:
            raise CameraError(f"Không có ảnh cho camera {camera_id}")
        return self.images[camera_id].copy()

    def um_per_px(self, camera_id: str) -> float:
        return self._scale

    def close(self) -> None:
        return None


class SimLabCamera:
    """Renders the SimLab world from the simulated top/bottom cameras."""

    name = "SimLab"

    def __init__(self, context: Any) -> None:
        self.context = context
        self._lock = threading.Lock()

    def _camera(self, camera_id: str) -> Any:
        camera = self.context.world.layout.first(f"camera_{camera_id}")
        if camera is None:
            raise CameraError(f"Layout SimLab không có camera {camera_id}")
        return camera

    def grab(self, camera_id: str) -> np.ndarray:
        from pnp_simlab.render.camera_render import CameraRenderer

        if camera_id not in CAMERA_IDS:
            raise CameraError(f"Camera không hợp lệ: {camera_id}")
        self._camera(camera_id)
        with self._lock:
            try:
                renderer = CameraRenderer(self.context.world)
                return renderer.render_top() if camera_id == "top" else renderer.render_bottom()
            except (KeyError, RuntimeError, ValueError) as exc:
                raise CameraError(f"SimLab không vẽ được ảnh: {exc}") from exc

    def um_per_px(self, camera_id: str) -> float:
        return float(self._camera(camera_id).um_per_px)

    def mount_offset(self, camera_id: str) -> tuple[float, float]:
        """Camera centre relative to the head (top camera) in mm."""
        camera = self._camera(camera_id)
        return float(camera.mount_offset_x_mm), float(camera.mount_offset_y_mm)

    def close(self) -> None:
        return None


class UsbCamera:
    """USB cameras through OpenCV ``VideoCapture`` (opened on first use)."""

    name = "USB"

    def __init__(self, indices: dict[str, int], um_per_px: float = 20.0) -> None:
        self.indices = {key: value for key, value in indices.items() if value >= 0}
        self._scale = um_per_px
        self._captures: dict[str, Any] = {}
        self._lock = threading.Lock()

    def _capture(self, camera_id: str) -> Any:
        if camera_id not in self.indices:
            raise CameraError(f"Hồ sơ máy không khai báo camera USB {camera_id}")
        if camera_id not in self._captures:
            try:
                import cv2
            except ImportError as exc:  # pragma: no cover - depends on the install
                raise CameraError("Thiếu OpenCV (gói opencv-python) để đọc camera USB") from exc
            capture = cv2.VideoCapture(self.indices[camera_id])
            if not capture.isOpened():
                raise CameraError(f"Không mở được camera USB số {self.indices[camera_id]}")
            self._captures[camera_id] = capture
        return self._captures[camera_id]

    def grab(self, camera_id: str) -> np.ndarray:
        with self._lock:
            capture = self._capture(camera_id)
            ok, frame = capture.read()
        if not ok or frame is None:
            raise CameraError(f"Camera {camera_id} không trả ảnh")
        return np.asarray(frame)

    def um_per_px(self, camera_id: str) -> float:
        return self._scale

    def close(self) -> None:
        with self._lock:
            for capture in self._captures.values():
                capture.release()
            self._captures.clear()


@dataclass(frozen=True)
class BlobResult:
    """Bright blob centre in pixels and its offset from the image centre in mm."""

    px: float
    py: float
    dx_mm: float
    dy_mm: float


def find_bright_blob(
    image: np.ndarray, um_per_px: float, threshold: int = FIDUCIAL_THRESHOLD
) -> BlobResult | None:
    """Centroid of the bright pixels (a white fiducial on a dark board), or None.

    The offset follows the SimLab camera convention used by the calibration page:
    image +x is machine +X and image +y is machine +Y.
    """
    if image.ndim != 3 or image.shape[2] < 3:
        return None
    mask = (
        (image[:, :, 0] > threshold) & (image[:, :, 1] > threshold) & (image[:, :, 2] > threshold)
    )
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    px, py = float(xs.mean()), float(ys.mean())
    height, width = image.shape[:2]
    mm_per_px = um_per_px / 1000.0
    return BlobResult(px, py, (px - width / 2.0) * mm_per_px, (py - height / 2.0) * mm_per_px)


def make_source(profile: Any, context: Any) -> CameraSource | None:
    """Camera source of a machine profile: SimLab world, USB cameras or none."""
    if profile.driver == "sim":
        return SimLabCamera(context)
    spec = profile.camera
    indices = {"top": spec.top_usb_index, "bottom": spec.bottom_usb_index}
    if all(value < 0 for value in indices.values()):
        return None
    return UsbCamera(indices, spec.top_um_per_px)
