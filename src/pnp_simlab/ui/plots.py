"""Plots: live position and pressure graphs with pyqtgraph."""
from __future__ import annotations

from collections import deque

import pyqtgraph as pg
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QVBoxLayout, QWidget

from pnp_simlab.servers.line_server import SimContext

SAMPLE_MS = 100
HISTORY = 600
POSITION_AXES = ("X", "Y", "Z1")
POSITION_COLORS = {"X": "#e06060", "Y": "#60c060", "Z1": "#6080e0"}
PRESSURE_COLORS = {"n1_pressure": "#e0c060", "n2_pressure": "#60c0e0"}


class PlotsView(QWidget):
    """Position and pressure curves sampled from the running world."""

    def __init__(self, context: SimContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.context = context
        self._times: deque[float] = deque(maxlen=HISTORY)
        self._positions: dict[str, deque[float]] = {
            axis: deque(maxlen=HISTORY) for axis in POSITION_AXES
        }
        self._pressures: dict[str, deque[float]] = {
            sensor: deque(maxlen=HISTORY) for sensor in PRESSURE_COLORS
        }
        self.position_plot = pg.PlotWidget(title="Vị trí (mm)")
        self.position_plot.addLegend()
        self.position_plot.showGrid(x=True, y=True, alpha=0.3)
        self.position_curves = {
            axis: self.position_plot.plot(
                pen=pg.mkPen(POSITION_COLORS[axis], width=2), name=axis
            )
            for axis in POSITION_AXES
        }
        self.pressure_plot = pg.PlotWidget(title="Áp suất (kPa)")
        self.pressure_plot.addLegend()
        self.pressure_plot.showGrid(x=True, y=True, alpha=0.3)
        self.pressure_curves = {
            sensor: self.pressure_plot.plot(
                pen=pg.mkPen(PRESSURE_COLORS[sensor], width=2), name=sensor
            )
            for sensor in PRESSURE_COLORS
        }
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(self.position_plot)
        layout.addWidget(self.pressure_plot)
        self._timer = QTimer(self)
        self._timer.setInterval(SAMPLE_MS)
        self._timer.timeout.connect(self.sample)
        self._timer.start()

    def sample(self) -> None:
        """Take one sample from the world and update the curves."""
        if not self.context.loaded:
            return
        world = self.context.world
        self._times.append(world.clock.sim_time)
        for axis, buffer in self._positions.items():
            buffer.append(world.axes.get(axis, 0.0))
        snapshot = world.pressure_snapshot()
        for sensor, buffer in self._pressures.items():
            buffer.append(snapshot.get(sensor, 0.0))
        times = list(self._times)
        for axis, curve in self.position_curves.items():
            curve.setData(times, list(self._positions[axis]))
        for sensor, curve in self.pressure_curves.items():
            curve.setData(times, list(self._pressures[sensor]))

    def stop(self) -> None:
        """Stop sampling (called when the window closes)."""
        self._timer.stop()
