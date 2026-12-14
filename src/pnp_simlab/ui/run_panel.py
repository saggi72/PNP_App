"""Run panel: server control, run/pause/step, speed, seed and reset."""
from __future__ import annotations

from collections.abc import Callable

import numpy as np
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from pnp_simlab.emulators.camera_service import make_frame_provider
from pnp_simlab.emulators.feeder_bus import FeederBus, FeederBusServer
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.http_server import HttpServer
from pnp_simlab.servers.line_server import LineServer, SimContext

TICK_MS = 50
STEP_S = 0.01
SPEED_SCALE = 10.0


class RunPanel(QWidget):
    """Start the SimLab servers and drive the simulation clock."""

    servers_changed = pyqtSignal(bool)

    def __init__(
        self,
        context: SimContext,
        layout_provider: Callable[[], Layout],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.context = context
        self.layout_provider = layout_provider
        self.trace: Callable[[float, str, str], None] | None = None
        self.line: LineServer | None = None
        self.feeder: FeederBusServer | None = None
        self.http: HttpServer | None = None
        self._build()
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        row1 = QHBoxLayout()
        self.btn_server = QPushButton("Bật server")
        self.btn_server.setCheckable(True)
        self.btn_server.setToolTip(
            "Mở cổng motion 5555, feeder 5556 và HTTP 8765 để app MS PnP Studio kết nối"
        )
        self.btn_run = QPushButton("Chạy")
        self.btn_run.setToolTip("Tiếp tục chạy mô phỏng theo thời gian thực")
        self.btn_pause = QPushButton("Tạm dừng")
        self.btn_pause.setToolTip("Đóng băng thời gian mô phỏng")
        self.btn_step = QPushButton("Từng bước")
        self.btn_step.setToolTip("Tiến 10 ms mô phỏng, dùng khi đang tạm dừng")
        self.btn_reset = QPushButton("Reset")
        self.btn_reset.setToolTip("Đưa máy ảo về trạng thái ban đầu")
        for button in (
            self.btn_server,
            self.btn_run,
            self.btn_pause,
            self.btn_step,
            self.btn_reset,
        ):
            row1.addWidget(button)
        layout.addLayout(row1)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Tốc độ"))
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(1, 500)
        self.speed_slider.setValue(10)
        self.speed_slider.setToolTip("Hệ số thời gian mô phỏng: 0.1× đến 50×")
        self.speed_label = QLabel("1×")
        row2.addWidget(self.speed_slider)
        row2.addWidget(self.speed_label)
        row2.addWidget(QLabel("Seed"))
        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(0, 2_147_483_647)
        self.seed_spin.setValue(1)
        self.seed_spin.setToolTip("Seed cho mọi số ngẫu nhiên; cùng seed cho cùng kết quả")
        row2.addWidget(self.seed_spin)
        row2.addWidget(QLabel("Motion"))
        self.motion_port = QSpinBox()
        self.motion_port.setRange(0, 65535)
        self.motion_port.setValue(5555)
        row2.addWidget(self.motion_port)
        row2.addWidget(QLabel("Feeder"))
        self.feeder_port = QSpinBox()
        self.feeder_port.setRange(0, 65535)
        self.feeder_port.setValue(5556)
        row2.addWidget(self.feeder_port)
        row2.addWidget(QLabel("HTTP"))
        self.http_port = QSpinBox()
        self.http_port.setRange(0, 65535)
        self.http_port.setValue(8765)
        row2.addWidget(self.http_port)
        layout.addLayout(row2)
        self.btn_server.toggled.connect(self._toggle_server)
        self.btn_run.clicked.connect(self._on_run)
        self.btn_pause.clicked.connect(self._on_pause)
        self.btn_step.clicked.connect(self._on_step)
        self.btn_reset.clicked.connect(self._on_reset)
        self.speed_slider.valueChanged.connect(self._on_speed)

    def _toggle_server(self, checked: bool) -> None:
        if checked:
            self._start_servers()
        else:
            self._stop_servers()

    def _start_servers(self) -> None:
        layout = self.layout_provider()
        self.context.load(layout)
        world = self.context.world
        world.clock.set_speed(self.speed_slider.value() / SPEED_SCALE)
        world.rng = np.random.default_rng(self.seed_spin.value())
        try:
            self.line = LineServer(
                self.context, port=self.motion_port.value(), trace=self.trace
            )
            self.line.start()
            self.feeder = FeederBusServer(
                FeederBus(world), port=self.feeder_port.value(), trace=self.trace
            )
            self.feeder.start()
            self.http = HttpServer(
                self.context,
                port=self.http_port.value(),
                frame_provider=make_frame_provider(self.context),
            )
            self.http.start()
        except Exception as exc:  # noqa: BLE001
            self._stop_servers()
            self.btn_server.blockSignals(True)
            self.btn_server.setChecked(False)
            self.btn_server.blockSignals(False)
            QMessageBox.critical(
                self,
                "Không mở được server",
                f"{exc}\n\nCách sửa: đổi cổng đang bị chiếm hoặc tắt ứng dụng đang dùng cổng đó.",
            )
            return
        self.btn_server.setText("Tắt server")
        self.servers_changed.emit(True)

    def _stop_servers(self) -> None:
        for server in (self.http, self.feeder, self.line):
            if server is not None:
                server.stop()
        self.http = None
        self.feeder = None
        self.line = None
        self.btn_server.setText("Bật server")
        self.servers_changed.emit(False)

    def stop(self) -> None:
        """Stop every server; called when the window closes."""
        self._timer.stop()
        if self.btn_server.isChecked():
            self.btn_server.blockSignals(True)
            self.btn_server.setChecked(False)
            self.btn_server.blockSignals(False)
        self._stop_servers()

    def _on_run(self) -> None:
        self.context.world.clock.resume()

    def _on_pause(self) -> None:
        self.context.world.clock.pause()

    def _on_step(self) -> None:
        world = self.context.world
        world.clock.step(STEP_S)
        world.update()
        world.update_pressures(STEP_S)

    def _on_reset(self) -> None:
        self.context.world.reset()

    def _on_speed(self, value: int) -> None:
        speed = value / SPEED_SCALE
        self.speed_label.setText(f"{speed:g}×")
        if self.context.loaded:
            self.context.world.clock.set_speed(speed)

    def _on_tick(self) -> None:
        if self.line is not None:
            return
        if not self.context.loaded:
            return
        world = self.context.world
        if world.clock.paused:
            return
        before = world.clock.sim_time
        world.clock.advance()
        dt_sim = world.clock.sim_time - before
        world.update()
        world.update_pressures(dt_sim)

    def ports_text(self) -> str:
        """Human readable list of the open ports, or a hint when stopped."""
        if self.line is None or self.feeder is None or self.http is None:
            return "Server: tắt"
        return (
            f"motion {self.line.port} · feeder {self.feeder.port} · http {self.http.port}"
        )
