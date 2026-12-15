"""Pre-run wizard: Connect → Home → Feeders → Calibration → Job → Ready, with live ticks."""
from __future__ import annotations

import yaml
from PyQt6.QtCore import QTimer, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pnp_app.readiness import (
    STEP_KEYS,
    FeederStock,
    Readiness,
    ReadinessInputs,
    evaluate,
    feeder_ids,
    is_calibrated,
)
from pnp_app.ui.calibration_page import calibration_path
from pnp_app.ui.job_page import JobPage
from pnp_app.ui.labels import text_color
from pnp_app.ui.safety import Confirm, always_confirm
from pnp_simlab.model.components import StripFeeder, TapeFeeder
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.ui.qt_bridge import QtEventBridge
from pnp_studio.ui.theme import current_palette

REFRESH_MS = 1000

# Step key -> (button text, page to open or '' for a machine action).
ACTIONS = {
    "connect": ("Kết nối", ""),
    "home": ("Home", ""),
    "feeders": ("Mở Feeder", "Feeder"),
    "calibration": ("Mở Hiệu chuẩn", "Hiệu chuẩn"),
    "job": ("Mở Job", "Job"),
    "ready": ("Đến trang Chạy", "Chạy"),
}


def load_calibration() -> dict[str, object] | None:
    """Stored calibration values, or None when missing or unreadable."""
    path = calibration_path()
    if not path.is_file():
        return None
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    return data if isinstance(data, dict) else None


class PrepPage(QWidget):
    """Checklist before running a job; every step updates itself."""

    navigate = pyqtSignal(str)
    readiness_changed = pyqtSignal(object)

    def __init__(
        self,
        controller: MachineController,
        bridge: QtEventBridge,
        context: SimContext,
        job_page: JobPage,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.context = context
        self.job_page = job_page
        self.confirm: Confirm = always_confirm
        self._packages_key: tuple[str, ...] | None = None
        self._unknown: tuple[str, ...] = ()
        self.readiness: Readiness = evaluate(ReadinessInputs())
        self._build_ui()
        bridge.state_changed.connect(lambda _state: self.refresh())
        self._timer = QTimer(self)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self.refresh()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        title = QLabel("Chuẩn bị chạy", self)
        title.setStyleSheet("font-size: 22px; font-weight: bold;")
        hint = QLabel(
            "Làm lần lượt các bước. Nút Bắt đầu ở trang Chạy chỉ mở khi mọi bước đã xong.", self
        )
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(hint)
        box = QFrame(self)
        grid = QGridLayout(box)
        self.marks: dict[str, QLabel] = {}
        self.details: dict[str, QLabel] = {}
        self.buttons: dict[str, QPushButton] = {}
        for row, key in enumerate(STEP_KEYS):
            mark = QLabel(box)
            mark.setFixedWidth(40)
            name = QLabel(f"{row + 1}. {self.readiness.step(key).title}", box)
            name.setStyleSheet("font-size: 17px; font-weight: bold;")
            detail = QLabel(box)
            detail.setWordWrap(True)
            text, _page = ACTIONS[key]
            button = QPushButton(text, box)
            button.setMinimumWidth(160)
            button.clicked.connect(lambda _=False, k=key: self._act(k))
            grid.addWidget(mark, row, 0)
            grid.addWidget(name, row, 1)
            grid.addWidget(detail, row, 2)
            grid.addWidget(button, row, 3)
            self.marks[key] = mark
            self.details[key] = detail
            self.buttons[key] = button
        grid.setColumnStretch(2, 1)
        layout.addWidget(box)
        layout.addStretch(1)

    # -- data -----------------------------------------------------------------
    def _feeders(self) -> tuple[FeederStock, ...]:
        stock: list[FeederStock] = []
        world_feeders = self.context.world.feeders if self.context.loaded else {}
        for component in self.context.layout.components:
            if isinstance(component, TapeFeeder | StripFeeder):
                state = world_feeders.get(component.id)
                stock.append(
                    FeederStock(
                        component.id,
                        state.count if state is not None else None,
                        bool(state.jammed) if state is not None else False,
                    )
                )
        return tuple(stock)

    def _unknown_packages(self, packages: tuple[str, ...]) -> tuple[str, ...]:
        if packages != self._packages_key:  # library lookup only when the job changed
            known = self.job_page.library_packages() if packages else set()
            self._unknown = tuple(sorted({p for p in packages if p not in known}))
            self._packages_key = packages
        return self._unknown

    def inputs(self) -> ReadinessInputs:
        """Snapshot of the machine, feeders, calibration and job."""
        steps = self.job_page.steps()
        packages = tuple(str(step["package"]) for step in steps)
        return ReadinessInputs(
            machine_state=self.controller.state.value,
            feeders=self._feeders(),
            calibrated=is_calibrated(load_calibration()),
            job_feeders=feeder_ids(steps),
            unknown_packages=self._unknown_packages(packages),
            invalid_rows=self.job_page.table.rowCount() - len(steps),
        )

    def refresh(self) -> Readiness:
        """Re-evaluate every step and update the ticks."""
        self.readiness = evaluate(self.inputs())
        theme = current_palette().name
        for step in self.readiness.steps:
            mark = self.marks[step.key]
            mark.setText("✔" if step.ok else "✖")
            color = text_color("ok" if step.ok else "error", theme)
            mark.setStyleSheet(f"font-size: 24px; font-weight: bold; color: {color};")
            self.details[step.key].setText(step.detail)
        state = self.controller.state.value
        self.buttons["connect"].setEnabled(state == "DISCONNECTED")
        self.buttons["home"].setEnabled(state in ("CONNECTED", "IDLE"))
        self.readiness_changed.emit(self.readiness)
        return self.readiness

    # -- actions --------------------------------------------------------------
    def _act(self, key: str) -> None:
        if key == "connect":
            self.controller.connect()
        elif key == "home":
            if self.confirm("Home", "Home máy? Các trục sẽ chuyển động về điểm gốc."):
                self.controller.home()
        else:
            self.navigate.emit(ACTIONS[key][1])

    def stop(self) -> None:
        """Stop the refresh timer."""
        self._timer.stop()

