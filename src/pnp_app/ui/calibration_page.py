"""Calibration page: nozzle and camera offsets stored in the user data directory."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pnp_simlab.model.components import CameraBase, CameraBottom, PcbTable
from pnp_simlab.render.camera_render import CameraRenderer
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.core.paths import user_data_dir
from pnp_studio.services.machine_controller import MachineController

FIELDS = (
    ("nozzle1_offset_x_mm", "Nozzle 1 — lệch X (mm)"),
    ("nozzle1_offset_y_mm", "Nozzle 1 — lệch Y (mm)"),
    ("nozzle2_offset_x_mm", "Nozzle 2 — lệch X (mm)"),
    ("nozzle2_offset_y_mm", "Nozzle 2 — lệch Y (mm)"),
    ("camera_offset_x_mm", "Camera dưới — lệch X (mm)"),
    ("camera_offset_y_mm", "Camera dưới — lệch Y (mm)"),
)

FIDUCIAL_THRESHOLD = 200
MEASURE_DELAY_MS = 1500


def calibration_path() -> Path:
    """Where the calibration values are stored."""
    return user_data_dir() / "calibration.yaml"


class CalibrationPage(QWidget):
    """Editable offsets with save/load and a move-to-camera helper."""

    def __init__(
        self,
        controller: MachineController,
        context: SimContext,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.context = context
        self._build_ui()
        self.load()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        box = QGroupBox("Bù lệch (mm)", self)
        form = QFormLayout(box)
        self.spins: dict[str, QDoubleSpinBox] = {}
        for key, label in FIELDS:
            spin = QDoubleSpinBox(box)
            spin.setRange(-50.0, 50.0)
            spin.setDecimals(3)
            spin.setSingleStep(0.05)
            form.addRow(label, spin)
            self.spins[key] = spin
        layout.addWidget(box)
        buttons = QHBoxLayout()
        self.btn_save = QPushButton("Lưu", self)
        self.btn_save.clicked.connect(self.save)
        self.btn_load = QPushButton("Tải lại", self)
        self.btn_load.clicked.connect(self.load)
        self.btn_measure = QPushButton("Đo tự động", self)
        self.btn_measure.setObjectName("primary")
        self.btn_measure.setToolTip(
            "Đưa đầu máy lên board, chụp camera trên và đo bù lệch fiducial"
        )
        self.btn_measure.clicked.connect(self.auto_measure)
        self.btn_camera = QPushButton("Đưa đầu máy tới camera dưới", self)
        self.btn_camera.clicked.connect(self.move_to_camera)
        buttons.addWidget(self.btn_save)
        buttons.addWidget(self.btn_load)
        buttons.addWidget(self.btn_measure)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_camera)
        layout.addLayout(buttons)
        layout.addStretch(1)

    def values(self) -> dict[str, float]:
        """Current offsets in mm."""
        return {key: spin.value() for key, spin in self.spins.items()}

    def save(self) -> None:
        """Write the offsets to the user data directory."""
        path = calibration_path()
        path.write_text(
            yaml.safe_dump(self.values(), allow_unicode=True, sort_keys=False), encoding="utf-8"
        )
        QMessageBox.information(self, "Hiệu chuẩn", f"Đã lưu {path}")

    def load(self) -> None:
        """Load the offsets from the user data directory."""
        path = calibration_path()
        if not path.is_file():
            return
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError:
            return
        for key, spin in self.spins.items():
            if key in data:
                try:
                    spin.setValue(float(data[key]))
                except (TypeError, ValueError):
                    continue

    def move_to_camera(self) -> None:
        """Move the head above the bottom camera of the layout."""
        camera = next(
            (c for c in self.context.layout.components if isinstance(c, CameraBottom)), None
        )
        if camera is None:
            QMessageBox.information(self, "Hiệu chuẩn", "Layout không có camera dưới")
            return
        self.controller.move_to({"X": camera.x_mm, "Y": camera.y_mm})

    def _board_origin(self) -> tuple[float, float] | None:
        """Machine coordinates of the board corner, or None without a board."""
        table = self.context.layout.first("pcb_table")
        if not isinstance(table, PcbTable):
            return None
        x0 = table.x_mm + (table.footprint_x_mm - table.board_width_mm) / 2.0
        y0 = table.y_mm + (table.footprint_y_mm - table.board_height_mm) / 2.0
        return x0, y0

    def measure_offset(self) -> tuple[float, float] | None:
        """Measure the fiducial offset from the top camera image.

        The white fiducials are found by colour threshold; the fiducial nearest
        the head is compared with its expected board position. Returns (dx, dy)
        in mm or None when the layout or the image cannot provide a measurement.
        """
        if not self.context.loaded:
            return None
        world = self.context.world
        table = world.layout.first("pcb_table")
        camera = world.layout.first("camera_top")
        if not isinstance(table, PcbTable) or not isinstance(camera, CameraBase):
            return None
        if not table.fiducials:
            return None
        origin = self._board_origin()
        if origin is None:
            return None
        board_x0, board_y0 = origin
        image = CameraRenderer(world).render_top()
        mask = (
            (image[:, :, 0] > FIDUCIAL_THRESHOLD)
            & (image[:, :, 1] > FIDUCIAL_THRESHOLD)
            & (image[:, :, 2] > FIDUCIAL_THRESHOLD)
        )
        ys, xs = np.nonzero(mask)
        if len(xs) == 0:
            return None
        scale = 1000.0 / camera.um_per_px
        center_x = world.axes["X"] + camera.mount_offset_x_mm
        center_y = world.axes["Y"] + camera.mount_offset_y_mm
        measured_x = center_x + (float(xs.mean()) - camera.width_px / 2.0) / scale
        measured_y = center_y + (float(ys.mean()) - camera.height_px / 2.0) / scale
        fiducials = [
            (board_x0 + fiducial.x_mm, board_y0 + fiducial.y_mm)
            for fiducial in table.fiducials
        ]
        expected_x, expected_y = min(
            fiducials,
            key=lambda point: (point[0] - center_x) ** 2 + (point[1] - center_y) ** 2,
        )
        return expected_x - measured_x, expected_y - measured_y

    def auto_measure(self) -> None:
        """Move the head over the first fiducial, then measure and fill the offsets."""
        origin = self._board_origin()
        table = self.context.layout.first("pcb_table")
        if origin is None or not isinstance(table, PcbTable) or not table.fiducials:
            QMessageBox.information(self, "Hiệu chuẩn", "Layout không có bàn PCB có fiducial")
            return
        first = table.fiducials[0]
        self.controller.move_to({"X": origin[0] + first.x_mm, "Y": origin[1] + first.y_mm})
        QTimer.singleShot(MEASURE_DELAY_MS, self._apply_measurement)

    def _apply_measurement(self) -> None:
        """Measure now and write the result into the nozzle 1 offset fields."""
        result = self.measure_offset()
        if result is None:
            QMessageBox.warning(
                self, "Hiệu chuẩn", "Không thấy fiducial — kiểm tra camera trên và board"
            )
            return
        dx, dy = result
        self.spins["nozzle1_offset_x_mm"].setValue(dx)
        self.spins["nozzle1_offset_y_mm"].setValue(dy)
        QMessageBox.information(
            self, "Hiệu chuẩn", f"Đo xong: lệch X {dx:.3f} mm, Y {dy:.3f} mm"
        )
