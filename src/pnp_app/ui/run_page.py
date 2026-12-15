"""Run page: the operator screen for a job — controls, live numbers and placement table."""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import replace

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QShowEvent
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pnp_app.run_options import RunOptions
from pnp_app.ui.job_page import JobRunner
from pnp_app.ui.labels import text_color
from pnp_app.ui.safety import Confirm, always_confirm
from pnp_simlab.servers.line_server import SimContext
from pnp_simlab.ui.view3d_widget import View3DWidget
from pnp_studio.ui.theme import current_palette

SECONDS_PER_HOUR = 3600.0
BUTTON_HEIGHT = 56
TICK_MS = 500
VIEW3D_MS = 40

COLUMNS = ("#", "Linh kiện", "Feeder", "Đích (mm)", "Trạng thái")

STEP_LABELS = {
    "pending": "Chờ",
    "running": "Đang chạy",
    "done": "Xong",
    "error": "Lỗi",
    "skipped": "Bỏ qua",
}
# Step state -> status kind; the colour comes from the active theme (labels.text_color).
STEP_KINDS = {
    "pending": "muted",
    "running": "info",
    "done": "ok",
    "error": "error",
    "skipped": "warn",
}


def step_color(state: str, theme: str | None = None) -> str:
    """Foreground colour of a step state for the given (default: active) theme."""
    name = theme if theme is not None else current_palette().name
    return text_color(STEP_KINDS.get(state, "muted"), name)

# Run-state chip: text and colour.
CHIPS = {
    "idle": ("Chờ", "#6b7280"),
    "running": ("Đang chạy", "#43a047"),
    "paused": ("Tạm dừng", "#e65100"),
    "error": ("Lỗi — chọn xử lý", "#e53935"),
    "done": ("Hoàn thành", "#1e88e5"),
    "stopped": ("Đã dừng", "#e53935"),
}


def format_duration(seconds: float) -> str:
    """``mm:ss`` (or ``h:mm:ss``) for a duration in seconds."""
    total = max(int(seconds), 0)
    hours, rest = divmod(total, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


class StatTile(QFrame):
    """A big number with a caption."""

    def __init__(self, caption: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        layout = QVBoxLayout(self)
        self.value = QLabel("--", self)
        self.value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.value.setStyleSheet("font-size: 28px; font-weight: bold;")
        title = QLabel(caption, self)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.value)
        layout.addWidget(title)

    def set_text(self, text: str) -> None:
        self.value.setText(text)


class RunPage(QWidget):
    """Operator view of the shared job runner."""

    def __init__(
        self,
        runner: JobRunner,
        start_job: Callable[[], None],
        parent: QWidget | None = None,
        context: SimContext | None = None,
    ) -> None:
        super().__init__(parent)
        self.runner = runner
        self.context = context
        self.view3d: View3DWidget | None = None
        self._layout_key = ""
        self._start_job = start_job
        self._total = 0
        self._done = 0
        self._errors = 0
        self._started_at: float | None = None
        self._finished_at: float | None = None
        self._failed_row = -1
        self._run_state = "idle"
        self._checks_ok = True
        self._checks_reason = ""
        self._override = False
        self.allow_override = False
        self.confirm: Confirm = always_confirm
        runner.ask_on_error = True
        self._build_ui()
        self._set_run_state("idle")
        runner.started.connect(self._on_started)
        runner.progress.connect(self._on_progress)
        runner.step_state.connect(self._on_step_state)
        runner.step_error.connect(self._on_step_error)
        runner.paused_changed.connect(self._on_paused_changed)
        runner.finished.connect(self._on_finished)
        self._timer = QTimer(self)
        self._timer.setInterval(TICK_MS)
        self._timer.timeout.connect(self._refresh_stats)
        self._timer.start()
        self._view_timer = QTimer(self)
        self._view_timer.setInterval(VIEW3D_MS)
        self._view_timer.timeout.connect(self._update_view3d)
        if self.view3d is not None:
            self._view_timer.start()

    # -- layout -------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        head = QHBoxLayout()
        self.chip = QLabel(self)
        self.chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.chip.setMinimumWidth(220)
        self.status = QLabel("Chưa chạy job", self)
        self.status.setStyleSheet("font-size: 16px; font-weight: bold;")
        head.addWidget(self.chip)
        head.addWidget(self.status, 1)
        layout.addLayout(head)

        buttons = QHBoxLayout()
        self.btn_run = self._button("Bắt đầu", self._start_with_options)
        self.btn_pause = self._button("Tạm dừng", self._toggle_pause)
        self.btn_stop = self._button("Dừng", self.runner.stop)
        buttons.addWidget(self.btn_run)
        buttons.addWidget(self.btn_pause)
        buttons.addWidget(self.btn_stop)
        self.btn_override = self._button("Bỏ qua kiểm tra", self._override_checks)
        self.btn_override.setToolTip("Kỹ sư: cho phép bắt đầu dù còn bước chuẩn bị chưa xong")
        buttons.addWidget(self.btn_override)
        buttons.addStretch(1)
        self.btn_retry = self._button("Thử lại", lambda: self.runner.resolve_failure("retry"))
        self.btn_skip = self._button("Bỏ qua", lambda: self.runner.resolve_failure("skip"))
        self.btn_abort = self._button("Hủy job", lambda: self.runner.resolve_failure("abort"))
        for button in (self.btn_retry, self.btn_skip, self.btn_abort):
            buttons.addWidget(button)
        layout.addLayout(buttons)

        options = QHBoxLayout()
        self.check_dry = QCheckBox("Chạy khô (không hút)", self)
        self.check_step = QCheckBox("Từng bước", self)
        self.check_step.setToolTip("Tạm dừng sau mỗi linh kiện; bấm Tiếp tục để làm linh kiện kế")
        self.check_vacuum = QCheckBox("Kiểm tra chân không", self)
        self.check_vacuum.setToolTip(
            "Đọc áp sau khi hút; không đạt thì hút lại, quá số lần thì bỏ vào hộp bỏ lỗi"
        )
        self.spin_start = QSpinBox(self)
        self.spin_start.setRange(1, 100000)
        self.spin_start.setPrefix("Từ dòng ")
        for widget in (self.check_dry, self.check_step, self.check_vacuum, self.spin_start):
            options.addWidget(widget)
        options.addStretch(1)
        layout.addLayout(options)

        self.progress = QProgressBar(self)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)

        tiles = QHBoxLayout()
        self.tile_placed = StatTile("Đã đặt", self)
        self.tile_elapsed = StatTile("Thời gian", self)
        self.tile_remaining = StatTile("Còn lại", self)
        self.tile_cph = StatTile("CPH", self)
        self.tile_errors = StatTile("Lỗi", self)
        for tile in (
            self.tile_placed,
            self.tile_elapsed,
            self.tile_remaining,
            self.tile_cph,
            self.tile_errors,
        ):
            tiles.addWidget(tile)
        layout.addLayout(tiles)

        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        if self.context is None:
            layout.addWidget(self.table, 1)
        else:
            self.view3d = View3DWidget(self.context.layout, self, compact=True)
            self._layout_key = self.context.layout.model_dump_json()
            split = QSplitter(Qt.Orientation.Horizontal, self)
            split.addWidget(self.table)
            split.addWidget(self.view3d)
            split.setSizes([450, 550])
            layout.addWidget(split, 1)

    def showEvent(self, event: QShowEvent | None) -> None:
        """Rebuild the 3D view when the layout was edited while this page was hidden."""
        super().showEvent(event)
        if self.view3d is None or self.context is None:
            return
        key = self.context.layout.model_dump_json()
        if key != self._layout_key:
            self._layout_key = key
            self.view3d.rebuild(self.context.layout, keep_view=True)

    def _update_view3d(self) -> None:
        """Animate the live view; skipped while the page is hidden."""
        if self.view3d is None or self.context is None:
            return
        if not self.isVisible() or not self.context.loaded:
            return
        self.view3d.update_from_world(self.context.world)

    def stop(self) -> None:
        """Stop the timers and release the 3D view."""
        self._timer.stop()
        self._view_timer.stop()
        if self.view3d is not None:
            self.view3d.close()

    def _button(self, text: str, slot: Callable[[], None]) -> QPushButton:
        button = QPushButton(text, self)
        button.setMinimumHeight(BUTTON_HEIGHT)
        button.setMinimumWidth(120)
        button.clicked.connect(slot)
        return button

    # -- state --------------------------------------------------------------
    def _set_run_state(self, state: str) -> None:
        self._run_state = state
        text, color = CHIPS[state]
        self.chip.setText(text)
        self.chip.setStyleSheet(
            f"background: {color}; color: white; font-size: 20px; font-weight: bold;"
            " padding: 8px 16px; border-radius: 6px;"
        )
        running = state in ("running", "paused", "error")
        self.btn_run.setEnabled(not running and (self._checks_ok or self._override))
        self.btn_run.setToolTip(
            "" if self._checks_ok or self._override else "Chưa sẵn sàng: " + self._checks_reason
        )
        self.btn_override.setVisible(
            self.allow_override and not running and not self._checks_ok and not self._override
        )
        self.btn_pause.setEnabled(state in ("running", "paused"))
        self.btn_pause.setText("Tiếp tục" if state == "paused" else "Tạm dừng")
        self.btn_stop.setEnabled(running)
        for button in (self.btn_retry, self.btn_skip, self.btn_abort):
            button.setVisible(state == "error")

    def run_options(self) -> RunOptions:
        """Options chosen on the page, on top of the runner's current options."""
        return replace(
            self.runner.options,
            dry_run=self.check_dry.isChecked(),
            step_mode=self.check_step.isChecked(),
            vacuum_check=self.check_vacuum.isChecked(),
            start_row=self.spin_start.value() - 1,
        )

    def _start_with_options(self) -> None:
        self.runner.options = self.run_options()
        self._start_job()

    def set_checks(self, ok: bool, reason: str = "") -> None:
        """Lock or unlock the start button from the pre-run checklist."""
        self._checks_ok = ok
        self._checks_reason = reason
        if ok:
            self._override = False
        self._set_run_state(self._run_state)

    def set_allow_override(self, allowed: bool) -> None:
        """Let the engineer start despite failed checks (after confirmation)."""
        self.allow_override = allowed
        if not allowed:
            self._override = False
        self._set_run_state(self._run_state)

    def _override_checks(self) -> None:
        if not self.allow_override:
            return
        text = "Còn bước chuẩn bị chưa xong:\n" + self._checks_reason + "\n\nVẫn cho phép bắt đầu?"
        if self.confirm("Bỏ qua kiểm tra", text):
            self._override = True
            self._set_run_state(self._run_state)

    def _toggle_pause(self) -> None:
        if self.runner.is_paused():
            self.runner.resume()
        else:
            self.runner.pause()

    def _on_started(self, steps: object) -> None:
        rows = steps if isinstance(steps, list) else []
        self._total = len(rows)
        self._done = 0
        self._errors = 0
        self._failed_row = -1
        self._override = False
        self._started_at = time.monotonic()
        self._finished_at = None
        self.table.setRowCount(0)
        for index, step in enumerate(rows):
            self.table.insertRow(index)
            values = (
                str(index + 1),
                str(step.get("part_code", "")),
                str(step.get("feeder_id", "")),
                f"({float(step.get('target_x', 0.0)):.1f}, {float(step.get('target_y', 0.0)):.1f})",
                "",
            )
            for column, value in enumerate(values):
                self.table.setItem(index, column, QTableWidgetItem(value))
            self._set_step_cell(index, "pending")
        self.progress.setValue(0)
        self._set_run_state("running")
        self._refresh_stats()

    def _set_step_cell(self, row: int, state: str) -> None:
        item = self.table.item(row, len(COLUMNS) - 1)
        if item is None:
            return
        item.setText(STEP_LABELS.get(state, state))
        item.setData(Qt.ItemDataRole.UserRole, state)
        item.setForeground(QColor(step_color(state)))

    def refresh_theme(self) -> None:
        """Recolour the step cells after the theme changed."""
        column = len(COLUMNS) - 1
        for row in range(self.table.rowCount()):
            item = self.table.item(row, column)
            if item is not None and item.data(Qt.ItemDataRole.UserRole):
                item.setForeground(QColor(step_color(str(item.data(Qt.ItemDataRole.UserRole)))))

    def _on_step_state(self, row: int, state: str) -> None:
        if 0 <= row < self.table.rowCount():
            self._set_step_cell(row, state)
            if state == "running":
                self.table.selectRow(row)
                self.table.scrollToItem(self.table.item(row, 0))
        if state == "running" and self.chip.text() == CHIPS["error"][0]:
            self._set_run_state("running")
        if state in ("done", "skipped"):
            self._done += 1
            self.progress.setValue(int(self._done / max(self._total, 1) * 100))
        self._refresh_stats()

    def _on_step_error(self, row: int, message: str) -> None:
        self._errors += 1
        self._failed_row = row
        self.status.setText(f"Lỗi ở dòng {row + 1}: {message}")
        self._set_run_state("error")
        self._refresh_stats()

    def _on_paused_changed(self, paused: bool) -> None:
        self._set_run_state("paused" if paused else "running")

    def _on_progress(self, step: int, total: int, message: str) -> None:
        self.status.setText(f"Bước {step + 1}/{total}: {message}")
        if total:
            self.progress.setValue(max(self.progress.value(), int((step / total) * 100)))

    def _on_finished(self, success: bool, message: str) -> None:
        self.status.setText(message)
        self._finished_at = time.monotonic()
        if success:
            self.progress.setValue(100)
        self._set_run_state("done" if success else "stopped")
        self._refresh_stats()

    # -- numbers ------------------------------------------------------------
    def job_summary(self) -> tuple[int, int, int]:
        """(rows, placed or skipped, errors) of the current or last job."""
        return self._total, self._done, self._errors

    def elapsed_s(self) -> float:
        """Seconds since the job started (frozen once it finished)."""
        if self._started_at is None:
            return 0.0
        end = self._finished_at if self._finished_at is not None else time.monotonic()
        return end - self._started_at

    def cph(self) -> float:
        """Placements per hour so far; 0 before the first placement."""
        elapsed = self.elapsed_s()
        if self._done == 0 or elapsed <= 0.0:
            return 0.0
        return self._done / elapsed * SECONDS_PER_HOUR

    def remaining_s(self) -> float | None:
        """Estimated seconds left, or None before the first placement."""
        if self._done == 0:
            return None
        return self.elapsed_s() / self._done * (self._total - self._done)

    def _refresh_stats(self) -> None:
        if self._started_at is None:
            return
        self.tile_placed.set_text(f"{self._done}/{self._total}")
        self.tile_elapsed.set_text(format_duration(self.elapsed_s()))
        remaining = self.remaining_s()
        self.tile_remaining.set_text("--" if remaining is None else format_duration(remaining))
        self.tile_cph.set_text(f"{self.cph():.0f}")
        self.tile_errors.set_text(str(self._errors))
