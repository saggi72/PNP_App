"""Job page: placement list editor and the job runner that drives the machine."""
from __future__ import annotations

import csv
import logging
import threading
from pathlib import Path

from PyQt6.QtCore import QObject, pyqtSignal
from PyQt6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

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
        self._stop = threading.Event()
        self._gate = threading.Event()
        self._gate.set()
        self._decision_ready = threading.Event()
        self._decision = "abort"
        self._thread: threading.Thread | None = None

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
        while not self._gate.wait(0.1):
            if self._stop.is_set():
                return False
        return not self._stop.is_set()

    def _wait_decision(self) -> str:
        while not self._decision_ready.wait(0.1):
            if self._stop.is_set():
                return "abort"
        self._decision_ready.clear()
        return "abort" if self._stop.is_set() else self._decision

    def _place(self, index: int, total: int, step: dict[str, float | str], vacuum: str) -> None:
        part = str(step["part_code"])
        self.progress.emit(index, total, f"Nhặt {part} tại feeder {step['feeder_id']}")
        self.controller.move_to(
            {"X": float(step["feeder_x"]), "Y": float(step["feeder_y"])}
        ).result(timeout=MOVE_TIMEOUT_S)
        self.controller.set_actuator(vacuum, True).result(timeout=IO_TIMEOUT_S)
        self.progress.emit(
            index,
            total,
            f"Đặt {part} tại ({float(step['target_x']):.1f}, {float(step['target_y']):.1f})",
        )
        self.controller.move_to(
            {"X": float(step["target_x"]), "Y": float(step["target_y"])}
        ).result(timeout=MOVE_TIMEOUT_S)
        self.controller.set_actuator(vacuum, False).result(timeout=IO_TIMEOUT_S)

    def _vacuum_off(self, vacuum: str) -> None:
        try:
            self.controller.set_actuator(vacuum, False).result(timeout=IO_TIMEOUT_S)
        except Exception:  # noqa: BLE001 - best effort after a failed placement
            logger.warning("could not switch the vacuum off after a failed placement")

    def _run(self, steps: list[dict[str, float | str]]) -> None:
        total = len(steps)
        vacuum = self.cfg.nozzles[0].vacuum_actuator
        index = 0
        try:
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
        buttons.addStretch(1)
        buttons.addWidget(self.btn_run)
        layout.addLayout(buttons)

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
        loaded, skipped = self.load_csv(Path(path))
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
        steps = self.steps()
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
        if not self.confirm("Chạy job", f"Chạy job {len(steps)} bước? Máy sẽ chuyển động."):
            return
        self.runner.start(steps)
