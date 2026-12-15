"""Run page: job progress, log and stop control."""
from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pnp_app.ui.job_page import JobRunner


class RunPage(QWidget):
    """Monitor of the shared job runner: progress bar, log and stop button."""

    def __init__(
        self,
        runner: JobRunner,
        start_job: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.runner = runner
        self._start_job = start_job
        self._build_ui()
        runner.progress.connect(self._on_progress)
        runner.finished.connect(self._on_finished)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.status = QLabel("Chưa chạy job", self)
        self.status.setStyleSheet("font-size: 16px; font-weight: bold;")
        layout.addWidget(self.status)
        self.progress = QProgressBar(self)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        buttons = QHBoxLayout()
        self.btn_run = QPushButton("Chạy job", self)
        self.btn_run.clicked.connect(self._start_job)
        self.btn_stop = QPushButton("Dừng", self)
        self.btn_stop.clicked.connect(self.runner.stop)
        buttons.addWidget(self.btn_run)
        buttons.addWidget(self.btn_stop)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        self.log = QListWidget(self)
        layout.addWidget(self.log, 1)

    def _on_progress(self, step: int, total: int, message: str) -> None:
        self.status.setText(f"Bước {step + 1}/{total}: {message}")
        self.progress.setValue(int((step / max(total, 1)) * 100))
        self.log.addItem(message)
        self.log.scrollToBottom()

    def _on_finished(self, success: bool, message: str) -> None:
        self.status.setText(message)
        self.progress.setValue(100 if success else self.progress.value())
        self.log.addItem(message)
        self.log.scrollToBottom()
