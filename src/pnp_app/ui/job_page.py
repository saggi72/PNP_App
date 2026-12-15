"""Job page: placement list editor and the job runner that drives the machine."""
from __future__ import annotations

import csv
import logging
import threading
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pnp_app.alignment import AlignmentResult, BoardTransform, apply_to_steps, fit_transform
from pnp_app.kicad_pos import parse_pos, read_placement_text, to_rows
from pnp_app.panelize import Panel, panelize, parse_skip
from pnp_app.run_options import FeederEmptyError, PickError, RunOptions
from pnp_app.ui.library_page import LibraryPage
from pnp_app.ui.safety import Confirm, always_confirm
from pnp_simlab.model.components import TapeFeeder
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.config.schema import MachineConfig
from pnp_studio.services.machine_controller import MachineController

logger = logging.getLogger(__name__)

COLUMNS = ("Linh kiện", "Feeder", "Package", "Đích X (mm)", "Đích Y (mm)", "Xoay (°)")
MOVE_TIMEOUT_S = 30.0
IO_TIMEOUT_S = 5.0


class JobRunner(QObject):
    """Runs a pick-and-place job in a background thread through the controller.

    The job can be paused between placements. With ``ask_on_error`` a failed
    placement waits for :meth:`resolve_failure` (retry, skip or abort) instead
    of ending the whole job.
    """

    progress = pyqtSignal(int, int, str)
    finished = pyqtSignal(bool, str)
    started = pyqtSignal(object)
    step_state = pyqtSignal(int, str)
    step_error = pyqtSignal(int, str)
    paused_changed = pyqtSignal(bool)

    def __init__(
        self,
        controller: MachineController,
        context: SimContext,
        cfg: MachineConfig,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.context = context
        self.cfg = cfg
        self.ask_on_error = False
        self.options = RunOptions()
        self._options = RunOptions()
        self._stop = threading.Event()
        self._gate = threading.Event()
        self._gate.set()
        # Set while the job thread waits at the pause gate (tests and diagnostics).
        self.held_at_gate = threading.Event()
        self._decision_ready = threading.Event()
        self._decision = "abort"
        self._thread: threading.Thread | None = None
        # Parts left in a feeder (None = unknown); defaults to the SimLab world counts.
        self.feeder_remaining: Callable[[str], int | None] = self._simlab_remaining

    def _simlab_remaining(self, feeder_id: str) -> int | None:
        if not getattr(self.context, "loaded", False):
            return None
        feeder = self.context.world.feeders.get(feeder_id)
        return None if feeder is None else int(feeder.count)

    def join(self, timeout_s: float) -> bool:
        """Wait (bounded) for the job thread to end; True when it has."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout_s)
        return not self.running()

    def running(self) -> bool:
        """True while a job thread is alive."""
        return self._thread is not None and self._thread.is_alive()

    def is_paused(self) -> bool:
        """True while the job waits for :meth:`resume`."""
        return not self._gate.is_set()

    def start(self, steps: list[dict[str, float | str]]) -> None:
        """Start the job; ignored when one is already running."""
        if self.running():
            return
        self._stop.clear()
        self._gate.set()
        self._decision_ready.clear()
        self._options = replace(self.options)  # snapshot: UI edits do not reach the thread
        self.started.emit(steps)
        self._thread = threading.Thread(target=self._run, args=(steps,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Ask the running job to stop after the current step."""
        self._stop.set()
        self._gate.set()
        self.resolve_failure("abort")

    def pause(self) -> None:
        """Hold the job before the next placement."""
        if self.running() and self._gate.is_set():
            self._gate.clear()
            self.paused_changed.emit(True)

    def resume(self) -> None:
        """Continue a paused job."""
        if not self._gate.is_set():
            self._gate.set()
            self.paused_changed.emit(False)

    def resolve_failure(self, action: str) -> None:
        """Answer a failed placement: ``retry``, ``skip`` or ``abort``."""
        self._decision = action if action in ("retry", "skip", "abort") else "abort"
        self._decision_ready.set()

    def _wait_gate(self) -> bool:
        """Block while paused; False when the job was stopped meanwhile."""
        if not self._gate.is_set():
            self.held_at_gate.set()  # the thread provably makes no machine call now
        try:
            while not self._gate.wait(0.1):
                if self._stop.is_set():
                    return False
        finally:
            self.held_at_gate.clear()
        return not self._stop.is_set()

    def _wait_decision(self) -> str:
        while not self._decision_ready.wait(0.1):
            if self._stop.is_set():
                return "abort"
        self._decision_ready.clear()
        return "abort" if self._stop.is_set() else self._decision

    def _move(self, targets: dict[str, float], speed: float) -> None:
        self.controller.move_to(targets, speed).result(timeout=MOVE_TIMEOUT_S)

    def _pick(self, step: dict[str, float | str], vacuum: str, speed: float) -> None:
        """Pick with optional vacuum check and retries; rejects the part when it fails."""
        options = self._options
        nozzle = self.cfg.nozzles[0]
        feeder = {"X": float(step["feeder_x"]), "Y": float(step["feeder_y"])}
        attempts = options.pick_retries + 1 if options.vacuum_check else 1
        feeder_id = str(step.get("feeder_id", ""))
        remaining = self.feeder_remaining(feeder_id) if feeder_id else None
        if remaining is not None and remaining <= 0 and not options.dry_run:
            raise FeederEmptyError(feeder_id)
        for attempt in range(attempts):
            self._move(feeder, speed)
            if options.dry_run:
                return
            self.controller.set_actuator(vacuum, True).result(timeout=IO_TIMEOUT_S)
            if not options.vacuum_check:
                return
            pressure = self.controller.read_sensor(nozzle.pressure_sensor).result(
                timeout=IO_TIMEOUT_S
            )
            if options.vacuum_ok(float(pressure)):
                return
            logger.info("pick attempt %d: %.1f kPa, not enough vacuum", attempt + 1, pressure)
            if options.reject_position:
                self._move(dict(options.reject_position), speed)
            self.controller.set_actuator(vacuum, False).result(timeout=IO_TIMEOUT_S)
        raise PickError(
            f"Không hút được linh kiện sau {attempts} lần (ngưỡng {options.vacuum_threshold_kpa} kPa)"
        )

    def _place(self, index: int, total: int, step: dict[str, float | str], vacuum: str) -> None:
        options = self._options
        part = str(step["part_code"])
        speed = options.speed_for(str(step.get("package", "")))
        prefix = "[Chạy khô] " if options.dry_run else ""
        self.progress.emit(index, total, f"{prefix}Nhặt {part} tại feeder {step['feeder_id']}")
        self._pick(step, vacuum, speed)
        rotation = float(step.get("rotation", 0.0) or 0.0)
        rotation_axis = self.cfg.nozzles[0].rotation_axis
        if options.rotate and rotation and any(a.name == rotation_axis for a in self.cfg.axes):
            self._move({rotation_axis: rotation}, speed)
        self.progress.emit(
            index,
            total,
            f"{prefix}Đặt {part} tại ({float(step['target_x']):.1f}, {float(step['target_y']):.1f})",
        )
        self._move({"X": float(step["target_x"]), "Y": float(step["target_y"])}, speed)
        if not options.dry_run:
            self.controller.set_actuator(vacuum, False).result(timeout=IO_TIMEOUT_S)

    def machine_lost(self) -> str:
        """Why the machine cannot continue (disconnected, estop, error) or empty."""
        state = getattr(getattr(self.controller, "state", None), "value", "")
        return {
            "DISCONNECTED": "mất kết nối",
            "ESTOP": "dừng khẩn cấp",
            "ERROR": "báo lỗi",
        }.get(str(state), "")

    def _vacuum_off(self, vacuum: str) -> None:
        try:
            self.controller.set_actuator(vacuum, False).result(timeout=IO_TIMEOUT_S)
        except Exception:  # noqa: BLE001 - best effort after a failed placement
            logger.warning("could not switch the vacuum off after a failed placement")

    def _run(self, steps: list[dict[str, float | str]]) -> None:
        total = len(steps)
        vacuum = self.cfg.nozzles[0].vacuum_actuator
        index = min(max(self._options.start_row, 0), total)
        try:
            for skipped in range(index):
                self.step_state.emit(skipped, "skipped")
            while index < total:
                if not self._wait_gate():
                    self.finished.emit(False, "Đã dừng")
                    return
                self.step_state.emit(index, "running")
                try:
                    self._place(index, total, steps[index], vacuum)
                except Exception as exc:  # noqa: BLE001 - decide below what to do
                    self.step_state.emit(index, "error")
                    self.step_error.emit(index, str(exc))
                    lost = self.machine_lost()
                    if lost:
                        self._vacuum_off(vacuum)
                        self.finished.emit(
                            False,
                            f"Đã dừng job: máy {lost} ở linh kiện {index + 1}/{total} ({exc}). "
                            "Kiểm tra máy, kết nối và home lại rồi chạy lại từ dòng này.",
                        )
                        return
                    if not self.ask_on_error:
                        self.finished.emit(False, str(exc))
                        return
                    self._vacuum_off(vacuum)
                    action = self._wait_decision()
                    if action == "retry":
                        continue
                    if action == "skip":
                        self.step_state.emit(index, "skipped")
                        index += 1
                        continue
                    self.finished.emit(False, f"Đã dừng: {exc}")
                    return
                self.step_state.emit(index, "done")
                index += 1
                if self._options.step_mode and index < total:
                    self.pause()
            self.finished.emit(True, f"Xong {total} linh kiện")
        except Exception as exc:  # noqa: BLE001 - the job must always report back
            self.finished.emit(False, str(exc))


class JobPage(QWidget):
    """Editable placement list; the run button starts the shared job runner."""

    def __init__(
        self,
        runner: JobRunner,
        context: SimContext,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.runner = runner
        self.context = context
        # Replaced by the unified window with a real Yes/No dialog.
        self.confirm: Confirm = always_confirm
        self.transform: BoardTransform | None = None
        self.panel = Panel()
        # Returns the head position for "measure fiducial"; set by the unified window.
        self.head_position: Callable[[], dict[str, float]] = dict
        # Returns the packages the mounted nozzle tip cannot pick; set by the unified window.
        self.nozzle_check: Callable[[list[str]], list[str]] = lambda _packages: []
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        self.table = QTableWidget(0, len(COLUMNS), self)
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        self.btn_add = QPushButton("Thêm", self)
        self.btn_add.clicked.connect(self.add_row)
        self.btn_remove = QPushButton("Xóa dòng", self)
        self.btn_remove.clicked.connect(self.remove_row)
        self.btn_import = QPushButton("Nhập CSV", self)
        self.btn_import.clicked.connect(self.import_csv)
        self.btn_run = QPushButton("Chạy job", self)
        self.btn_run.clicked.connect(self.start_job)
        buttons.addWidget(self.btn_add)
        buttons.addWidget(self.btn_remove)
        buttons.addWidget(self.btn_import)
        self.btn_import_pos = QPushButton("Nhập .pos KiCad", self)
        self.btn_import_pos.clicked.connect(self.import_pos_dialog)
        buttons.addWidget(self.btn_import_pos)
        buttons.addStretch(1)
        buttons.addWidget(self.btn_run)
        layout.addLayout(buttons)
        layout.addWidget(self._build_board_box())

    def _build_board_box(self) -> QGroupBox:
        box = QGroupBox("Panel và căn chỉnh fiducial", self)
        grid = QGridLayout(box)
        self.spin_cols = self._spin(1, 50, 1, 0)
        self.spin_rows = self._spin(1, 50, 1, 0)
        self.spin_pitch_x = self._spin(0.0, 1000.0, 0.0, 2)
        self.spin_pitch_y = self._spin(0.0, 1000.0, 0.0, 2)
        self.skip_edit = QLineEdit(box)
        self.skip_edit.setPlaceholderText("Bản lỗi bỏ qua: cột,hàng; ví dụ 2,1; 3,2")
        for spin in (self.spin_cols, self.spin_rows, self.spin_pitch_x, self.spin_pitch_y):
            spin.valueChanged.connect(self._update_panel)
        self.skip_edit.editingFinished.connect(self._update_panel)
        grid.addWidget(QLabel("Cột × hàng:", box), 0, 0)
        grid.addWidget(self.spin_cols, 0, 1)
        grid.addWidget(self.spin_rows, 0, 2)
        grid.addWidget(QLabel("Bước X / Y (mm):", box), 0, 3)
        grid.addWidget(self.spin_pitch_x, 0, 4)
        grid.addWidget(self.spin_pitch_y, 0, 5)
        grid.addWidget(self.skip_edit, 1, 0, 1, 6)
        self.fid_table = QTableWidget(3, 4, box)
        self.fid_table.setHorizontalHeaderLabels(
            ("Thiết kế X", "Thiết kế Y", "Đo được X", "Đo được Y")
        )
        self.fid_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.fid_table.setMaximumHeight(130)
        grid.addWidget(self.fid_table, 2, 0, 1, 6)
        self.btn_measure_fid = QPushButton("Lấy vị trí đầu máy cho dòng chọn", box)
        self.btn_measure_fid.clicked.connect(self.measure_selected_fiducial)
        self.check_scale = QCheckBox("Cho phép tỉ lệ", box)
        self.btn_align = QPushButton("Tính căn chỉnh", box)
        self.btn_align.setObjectName("primary")
        self.btn_align.clicked.connect(self.compute_alignment)
        self.btn_clear_align = QPushButton("Bỏ căn chỉnh", box)
        self.btn_clear_align.clicked.connect(self.clear_alignment)
        grid.addWidget(self.btn_measure_fid, 3, 0, 1, 2)
        grid.addWidget(self.check_scale, 3, 2)
        grid.addWidget(self.btn_align, 3, 3, 1, 2)
        grid.addWidget(self.btn_clear_align, 3, 5)
        self.board_status = QLabel("Chưa căn chỉnh · 1 bản mạch", box)
        self.board_status.setWordWrap(True)
        grid.addWidget(self.board_status, 4, 0, 1, 6)
        return box

    def _spin(self, low: float, high: float, value: float, decimals: int) -> QDoubleSpinBox:
        spin = QDoubleSpinBox(self)
        spin.setRange(low, high)
        spin.setDecimals(decimals)
        spin.setValue(value)
        return spin

    # -- panel and alignment ------------------------------------------------------
    def _update_panel(self) -> None:
        try:
            skip = parse_skip(self.skip_edit.text())
        except ValueError as exc:
            self.board_status.setText(str(exc))
            return
        self.panel = Panel(
            int(self.spin_cols.value()),
            int(self.spin_rows.value()),
            self.spin_pitch_x.value(),
            self.spin_pitch_y.value(),
            skip,
        )
        self._show_board_status()

    def _show_board_status(self, extra: str = "") -> None:
        if self.transform is None:
            align = "Chưa căn chỉnh"
        else:
            t = self.transform
            align = (
                f"Căn chỉnh: dời ({t.tx:+.3f}, {t.ty:+.3f}) mm, xoay {t.angle_deg:+.3f}°, "
                f"tỉ lệ {t.scale:.5f}"
            )
        self.board_status.setText(f"{align} · {self.panel.board_count} bản mạch{extra}")

    def fiducial_pairs(self) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
        """(design, measured) points of the complete fiducial rows."""
        design: list[tuple[float, float]] = []
        measured: list[tuple[float, float]] = []
        for row in range(self.fid_table.rowCount()):
            try:
                values = [float(self.fid_table.item(row, c).text()) for c in range(4)]
            except (AttributeError, ValueError):
                continue
            design.append((values[0], values[1]))
            measured.append((values[2], values[3]))
        return design, measured

    def set_fiducial(self, row: int, design: tuple[float, float], measured: tuple[float, float]) -> None:
        """Fill one fiducial row."""
        for column, value in enumerate((*design, *measured)):
            self.fid_table.setItem(row, column, QTableWidgetItem(f"{value:.3f}"))

    def measure_selected_fiducial(self) -> None:
        """Copy the current head X/Y into the measured columns of the selected row."""
        row = max(self.fid_table.currentRow(), 0)
        position = self.head_position()
        if "X" not in position or "Y" not in position:
            self.board_status.setText("Chưa có vị trí đầu máy (kết nối và home trước)")
            return
        self.fid_table.setItem(row, 2, QTableWidgetItem(f"{position['X']:.3f}"))
        self.fid_table.setItem(row, 3, QTableWidgetItem(f"{position['Y']:.3f}"))

    def compute_alignment(self) -> AlignmentResult | None:
        """Fit the board transform from the fiducial table."""
        design, measured = self.fiducial_pairs()
        try:
            result = fit_transform(design, measured, self.check_scale.isChecked())
        except ValueError as exc:
            self.board_status.setText(f"Không căn chỉnh được: {exc}")
            return None
        self.transform = result.transform
        self._show_board_status(
            f" · sai số RMS {result.rms_mm:.3f} mm, lớn nhất {result.max_mm:.3f} mm "
            f"({len(design)} fiducial)"
        )
        return result

    def clear_alignment(self) -> None:
        self.transform = None
        self._show_board_status()

    def run_steps(self) -> list[dict[str, float | str]]:
        """Steps to run: every good panel board, then mapped through the alignment."""
        steps = panelize(self.steps(), self.panel)
        return apply_to_steps(steps, self.transform) if self.transform is not None else steps

    # -- KiCad import -------------------------------------------------------------
    def feeder_for_packages(self) -> dict[str, str]:
        """First feeder of the layout holding each package."""
        result: dict[str, str] = {}
        for component in self.context.layout.components:
            if isinstance(component, TapeFeeder) and component.package not in result:
                result[component.package] = component.id
        return result

    def load_pos(self, path: Path, side: str = "top") -> int:
        """Append the placements of a KiCad .pos file; returns the row count added."""
        rows = to_rows(
            parse_pos(read_placement_text(path)),
            side,
            feeder_for=self.feeder_for_packages(),
        )
        for part, feeder, package, x, y, rotation in rows:
            self.add_row(part, feeder, package, x, y, rotation)
        return len(rows)

    def import_pos_dialog(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Nhập vị trí từ KiCad", "", "KiCad position (*.pos *.csv);;Tất cả (*.*)"
        )
        if not path:
            return
        try:
            count = self.load_pos(Path(path))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Job", f"Không nhập được {path}: {exc}")
            return
        QMessageBox.information(self, "Job", f"Đã nhập {count} linh kiện mặt trên từ {path}")

    def add_row(
        self,
        part_code: str = "R0603",
        feeder_id: str = "",
        package: str = "0603",
        target_x: float = 100.0,
        target_y: float = 100.0,
        rotation: float = 0.0,
    ) -> None:
        """Append one placement row."""
        row = self.table.rowCount()
        self.table.insertRow(row)
        values = (
            part_code,
            feeder_id,
            package,
            f"{target_x:g}",
            f"{target_y:g}",
            f"{rotation:g}",
        )
        for column, value in enumerate(values):
            self.table.setItem(row, column, QTableWidgetItem(str(value)))

    def remove_row(self) -> None:
        """Remove the selected row."""
        row = self.table.currentRow()
        if row >= 0 and self.confirm("Xóa dòng", f"Xóa dòng {row + 1} khỏi job?"):
            self.table.removeRow(row)

    def load_csv(self, path: Path) -> tuple[int, int]:
        """Load placements from a CSV file; returns (loaded, skipped) counts.

        Columns: part_code, feeder_id, package, target_x, target_y, rotation.
        A header row is detected and skipped; malformed rows are skipped.
        """
        loaded = 0
        skipped = 0
        read_placement_text(path)  # size and type check before parsing
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            for row_index, row in enumerate(csv.reader(handle)):
                if len(row) < 5:
                    skipped += 1
                    continue
                try:
                    part_code = row[0].strip()
                    feeder_id = row[1].strip()
                    package = row[2].strip()
                    target_x = float(row[3])
                    target_y = float(row[4])
                    rotation = float(row[5]) if len(row) > 5 and row[5].strip() else 0.0
                except ValueError:
                    if row_index == 0:
                        continue  # header row
                    skipped += 1
                    continue
                if not part_code:
                    skipped += 1
                    continue
                self.add_row(part_code, feeder_id, package, target_x, target_y, rotation)
                loaded += 1
        return loaded, skipped

    def import_csv(self) -> None:
        """Pick a CSV file and load its placements into the table."""
        path, _ = QFileDialog.getOpenFileName(self, "Nhập job từ CSV", "", "CSV (*.csv)")
        if not path:
            return
        try:
            loaded, skipped = self.load_csv(Path(path))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Job", f"Không nhập được {path}: {exc}")
            return
        QMessageBox.information(
            self,
            "Job",
            f"Đã nhập {loaded} dòng" + (f", bỏ qua {skipped} dòng lỗi" if skipped else ""),
        )

    def steps(self) -> list[dict[str, float | str]]:
        """Read the table into job steps, resolving feeder positions from the layout."""
        feeders = {
            component.id: component
            for component in self.context.layout.components
            if isinstance(component, TapeFeeder)
        }
        result: list[dict[str, float | str]] = []
        for row in range(self.table.rowCount()):
            try:
                part_code = self.table.item(row, 0).text().strip()
                feeder_id = self.table.item(row, 1).text().strip()
                package = self.table.item(row, 2).text().strip()
                target_x = float(self.table.item(row, 3).text())
                target_y = float(self.table.item(row, 4).text())
            except (AttributeError, ValueError):
                continue
            try:
                rotation = float(self.table.item(row, 5).text())
            except (AttributeError, ValueError):
                rotation = 0.0
            feeder = feeders.get(feeder_id)
            result.append(
                {
                    "part_code": part_code,
                    "feeder_id": feeder_id,
                    "package": package,
                    "feeder_x": feeder.x_mm if feeder is not None else 0.0,
                    "feeder_y": feeder.y_mm if feeder is not None else 0.0,
                    "target_x": target_x,
                    "target_y": target_y,
                    "rotation": rotation,
                }
            )
        return result

    def library_packages(self) -> set[str]:
        """Package names known by the component library."""
        library = LibraryPage()
        try:
            return {name for name, _width, _length, _height in library.packages()}
        finally:
            library.deleteLater()

    def unknown_packages(self) -> list[str]:
        """Packages used by the job that the library does not know."""
        known = self.library_packages()
        return sorted(
            {str(step["package"]) for step in self.steps() if str(step["package"]) not in known}
        )

    def start_job(self) -> None:
        """Validate and start the job runner."""
        if self.runner.running():
            QMessageBox.information(self, "Job", "Job đang chạy")
            return
        steps = self.run_steps()
        if not steps:
            QMessageBox.information(self, "Job", "Chưa có dòng nào trong job")
            return
        unknown = self.unknown_packages()
        if unknown:
            QMessageBox.warning(
                self,
                "Job",
                "Package chưa có trong thư viện: " + ", ".join(unknown),
            )
            return
        unfit = self.nozzle_check(sorted({str(step["package"]) for step in steps}))
        if unfit:
            QMessageBox.warning(
                self,
                "Job",
                "Tip nozzle đang gắn không gắp được package: "
                + ", ".join(unfit)
                + ". Thay tip ở trang Console & vị trí.",
            )
            return
        if not self.confirm("Chạy job", f"Chạy job {len(steps)} bước? Máy sẽ chuyển động."):
            return
        self.runner.start(steps)
