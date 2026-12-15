"""Results view: placement error scatter, histogram, CPH and failed picks."""
from __future__ import annotations

import numpy as np
import pyqtgraph as pg
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QLabel, QVBoxLayout, QWidget

from pnp_simlab.servers.line_server import SimContext

REFRESH_MS = 500
GOAL_MM = 0.03
HISTOGRAM_BINS = 20


class ResultsView(QWidget):
    """Placement accuracy against the ±0.03 mm goal plus throughput numbers."""

    def __init__(self, context: SimContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self.scatter = pg.PlotWidget(title="Sai số đặt theo vị trí đích (mm)")
        self.scatter.showGrid(x=True, y=True, alpha=0.3)
        self.scatter.setLabel("bottom", "X đích (mm)")
        self.scatter.setLabel("left", "Y đích (mm)")
        self.scatter_curve = self.scatter.plot(
            pen=None, symbol="o", symbolSize=6, symbolBrush="#e06060"
        )
        self.histogram = pg.PlotWidget(title="Histogram sai số (mm)")
        self.histogram.showGrid(x=True, y=True, alpha=0.3)
        self.histogram_curve = self.histogram.plot(
            stepMode="center", fillLevel=0, brush="#6080e0", pen=pg.mkPen("#a0b0ff")
        )
        self.goal_line = pg.InfiniteLine(
            pos=GOAL_MM, angle=90, pen=pg.mkPen("#e0c060", width=2)
        )
        self.histogram.addItem(self.goal_line)
        self.summary = QLabel("Chưa có lần đặt nào")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.summary)
        layout.addWidget(self.scatter)
        layout.addWidget(self.histogram)
        self._timer = QTimer(self)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()

    def refresh(self) -> None:
        """Recompute the scatter, histogram and summary from the world."""
        if not self.context.loaded:
            return
        world = self.context.world
        placements = world.placements
        errors = [placement.error_mm for placement in placements]
        self.scatter_curve.setData(
            [placement.target_x_mm for placement in placements],
            [placement.target_y_mm for placement in placements],
        )
        if errors:
            counts, edges = np.histogram(errors, bins=HISTOGRAM_BINS)
            self.histogram_curve.setData(edges, counts)
        else:
            self.histogram_curve.setData([], [])
        failed = sum(
            1
            for event in world.events.events
            if event.category == "pick" and event.message.startswith("fail")
        )
        sim_time = world.clock.sim_time
        cph = len(placements) / sim_time * 3600.0 if sim_time > 0.0 else 0.0
        max_error = max(errors) if errors else 0.0
        within = sum(1 for error in errors if error <= GOAL_MM)
        self.summary.setText(
            f"Đặt: {len(placements)} · CPH: {cph:.0f} · Nhặt hỏng: {failed} · "
            f"Sai số max: {max_error:.3f} mm · Đạt ±{GOAL_MM:g} mm: {within}/{len(placements)}"
        )

    def stop(self) -> None:
        """Stop refreshing (called when the window closes)."""
        self._timer.stop()
