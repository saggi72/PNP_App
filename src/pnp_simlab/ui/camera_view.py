"""Camera view: live top and bottom camera images."""
from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

from pnp_simlab.emulators.camera_service import make_frame_provider
from pnp_simlab.servers.line_server import SimContext

REFRESH_MS = 500


class CameraView(QWidget):
    """Shows the top and bottom camera frames, refreshed while running."""

    def __init__(self, context: SimContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self._provider = make_frame_provider(context)
        self.top_label = QLabel("Camera trên")
        self.bottom_label = QLabel("Camera dưới")
        for label in (self.top_label, self.bottom_label):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label.setMinimumSize(320, 240)
            label.setStyleSheet("background: #202020; color: #cccccc;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.top_label)
        layout.addWidget(self.bottom_label)
        self._timer = QTimer(self)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

    def refresh(self) -> None:
        """Grab one frame per camera and show it."""
        self._show("top", self.top_label)
        self._show("bottom", self.bottom_label)

    def _show(self, camera_id: str, label: QLabel) -> None:
        if not self.context.loaded:
            label.setText(f"Camera {camera_id}: chưa chạy")
            return
        data = self._provider(camera_id)
        if data is None:
            label.setPixmap(QPixmap())
            label.setText(f"Camera {camera_id}: mất tín hiệu")
            return
        pixmap = QPixmap()
        if not pixmap.loadFromData(data):
            label.setText(f"Camera {camera_id}: ảnh hỏng")
            return
        label.setPixmap(
            pixmap.scaled(
                label.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def stop(self) -> None:
        """Stop refreshing (called when the window closes)."""
        self._timer.stop()
