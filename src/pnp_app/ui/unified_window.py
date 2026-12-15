"""Unified window: MS PnP Studio sidebar with the machine page and the SimLab bench.

The machine page drives the SimLab world directly through
:class:`pnp_app.hal.simlab_driver.SimLabMotionDriver`, so connect / home / jog /
actuators work in-process and the 3D view follows every move.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from PyQt6 import sip
from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from pnp_app.camera import make_source
from pnp_app.error_history import ErrorHistory
from pnp_app.machine_setup import build_machine, ensure_simlab_profile
from pnp_app.maintenance_schedule import reminder_text
from pnp_app.nozzles import unfit_packages
from pnp_app.pin import uses_factory_pin
from pnp_app.prefs import UiPrefs, load_prefs, save_prefs
from pnp_app.readiness import Readiness
from pnp_app.shift_log import JobRecord, append_record, make_record
from pnp_app.ui.calibration_page import CalibrationPage
from pnp_app.ui.dashboard_page import DashboardPage
from pnp_app.ui.feeder_page import FeederPage
from pnp_app.ui.help_page import HelpPage
from pnp_app.ui.job_page import JobPage, JobRunner
from pnp_app.ui.labels import CONNECTED_STATES, STATE_COLORS, STATE_LABELS
from pnp_app.ui.library_page import LibraryPage
from pnp_app.ui.maintenance_page import MaintenancePage
from pnp_app.ui.operation_page import OperationPage
from pnp_app.ui.prep_page import PrepPage
from pnp_app.ui.profile_page import ProfilePage
from pnp_app.ui.reports_page import ReportsPage
from pnp_app.ui.run_page import RunPage
from pnp_app.ui.safety import AccessControl, EstopBanner, Role, ask_confirmation
from pnp_app.ui.settings_page import SettingsPage
from pnp_app.ui.sidebar import SIDEBAR_GROUPS, GroupedSidebar
from pnp_app.ui.tools_page import ToolsPage
from pnp_app.ui.touch import make_touch_friendly
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_simlab.ui.simlab_page import SimLabPage
from pnp_studio.config.profile import SIMLAB_PROFILE_NAME, MachineProfile
from pnp_studio.config.profile_store import ProfileStore
from pnp_studio.config.schema import MachineConfig
from pnp_studio.core.errors import ERROR_CATALOG, ErrorCode, PnpError
from pnp_studio.core.events import EventBus
from pnp_studio.services.machine_controller import MachineController
from pnp_studio.ui.machine_page import MachinePage
from pnp_studio.ui.qt_bridge import QtEventBridge
from pnp_studio.ui.theme import DARK, LIGHT, apply_theme, current_palette

SIDEBAR_ITEMS: list[tuple[str, str]] = [
    item for _group, items in SIDEBAR_GROUPS for item in items
]

MAINTENANCE_CHECK_MS = 60_000
REAL_MACHINE_SPEED_LIMIT = 0.2
HEADER_AXES_PER_ROW = 3

SIDEBAR_MIN_WIDTH = 190
SIDEBAR_MAX_WIDTH = 240
SIDEBAR_MIN_WIDTH = 210

logger = logging.getLogger(__name__)


def format_position(value: float) -> str:
    """Axis position for the header: fixed width, sign kept, 3 decimals."""
    return f"{value:+9.3f}"


class CurrentPageStack(QStackedWidget):
    """Stack whose size hints follow the visible page only.

    A plain QStackedWidget asks for the largest page; inside the page scroll
    area that made every page (even the operation screen) scroll sideways.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.currentChanged.connect(lambda _i: self.updateGeometry())

    def sizeHint(self) -> QSize:
        page = self.currentWidget()
        return page.sizeHint() if page is not None else super().sizeHint()

    def minimumSizeHint(self) -> QSize:
        page = self.currentWidget()
        return page.minimumSizeHint() if page is not None else super().minimumSizeHint()


class UnifiedWindow(QMainWindow):
    """One window: machine control on the left, the SimLab bench inside."""

    _reconfigured = pyqtSignal(object, object)
    profile_switched = pyqtSignal(bool)

    def __init__(self, layout: Layout) -> None:
        super().__init__()
        self.prefs: UiPrefs = load_prefs()
        self._apply_prefs_theme()
        self._layout = layout
        self.setWindowTitle(self.tr("MS PnP Studio — SimLab"))
        self.resize(1500, 950)
        self.context = SimContext(layout)
        # Build the world now so the SimLab run panel timer starts ticking it;
        # the machine page drives this same world directly.
        _ = self.context.world
        self.profile_store = ProfileStore()
        ensure_simlab_profile(self.profile_store, self.context)
        self.profile = self._startup_profile()
        self.driver, self.cfg = build_machine(self.profile, self.context)
        self.bus = EventBus()
        self.controller = MachineController(self.driver, self.cfg, self.bus)
        self.bridge = QtEventBridge(self.bus, self)
        self.job_runner = JobRunner(self.controller, self.context, self.cfg, self)
        self.access = AccessControl(Role.OPERATOR, self)
        self._real_confirmed: set[str] = set()
        self._pending_switch: tuple[object, MachineProfile, Any, MachineConfig, Any] | None = None
        self._reconfigured.connect(self._on_reconfigured)
        self.access.pin_hash = lambda: self.prefs.engineer_pin_hash
        self.controller.connect_guard = self._real_machine_guard
        self.error_history = ErrorHistory()
        self.error_history.load()
        self._build_ui()
        self.controller.start()
        self.bridge.state_changed.connect(self._on_state_changed)
        self.bridge.position_changed.connect(self._on_position_changed)
        self.bridge.error_raised.connect(self._on_error)
        self._job_started_at: datetime | None = None
        self.job_runner.started.connect(self._on_job_started)
        self.job_runner.finished.connect(self._on_job_finished)

    def _build_ui(self) -> None:
        central = QWidget(self)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        self.estop_banner = EstopBanner(central)
        self.estop_banner.reset_requested.connect(self.controller.reset)
        outer.addWidget(self.estop_banner)
        body = QWidget(central)
        outer.addWidget(body, 1)
        layout = QHBoxLayout(body)
        self.sidebar = GroupedSidebar(central)
        self.sidebar.setMinimumWidth(SIDEBAR_MIN_WIDTH)
        self.sidebar.setMaximumWidth(SIDEBAR_MAX_WIDTH)
        self.sidebar.setMinimumWidth(SIDEBAR_MIN_WIDTH)
        for group, items in SIDEBAR_GROUPS:
            for title, description in items:
                self.sidebar.add_page(title, description, group)
        self.pages = CurrentPageStack(central)
        self.machine_page = MachinePage(self.controller, self.cfg, self.bridge, self.pages)
        self.simlab_page = SimLabPage(self._layout, self.pages, context=self.context)
        self.dashboard_page = DashboardPage(
            self.controller, self.bridge, self.context, self.cfg, self.pages
        )
        self.calibration_page = CalibrationPage(self.controller, self.context, self.pages)
        self.library_page = LibraryPage(self.pages)
        self.feeder_page = FeederPage(self.context, self.pages)
        self.job_page = JobPage(self.job_runner, self.context, self.pages)
        self.run_page = RunPage(
            self.job_runner, self.job_page.start_job, self.pages, context=self.context
        )
        self.prep_page = PrepPage(
            self.controller, self.bridge, self.context, self.job_page, self.pages
        )
        self.maintenance_page = MaintenancePage(self.context, self.pages)
        self.reports_page = ReportsPage(self.context, self.pages)
        self.help_page = HelpPage(self.pages, history=self.error_history)
        self.profile_page = ProfilePage(self.profile_store, self.pages)
        self.tools_page = ToolsPage(self.controller, self.profile.name, self.pages)
        self._last_position: dict[str, float] = {}
        self.tools_page.current_position = lambda: dict(self._last_position)
        self.job_page.head_position = lambda: dict(self._last_position)
        self.tools_page.operator_name = lambda: self.prefs.operator_name
        self.tools_page.set_tips([n.id for n in self.profile.nozzles], self.profile.tips)
        self.job_page.nozzle_check = lambda packages: unfit_packages(
            self.tools_page.mounted_tip(self.profile.nozzles[0].id), packages
        )
        self.operation_page = OperationPage(
            self.controller,
            self.bridge,
            self.context,
            self.job_page,
            self.job_runner,
            lambda: self.profile,
            self.pages,
        )
        self.operation_page.estop_requested.connect(self._on_estop)
        self.operation_page.set_camera_source(make_source(self.profile, self.context))
        self.operation_page.port_changed.connect(self.set_serial_port)
        self.profile_page.set_active(self.profile.name)
        self.settings_page = SettingsPage(self.prefs, self.pages)
        page_widgets = {
            "Cài đặt": self.settings_page,
            "Vận hành": self.operation_page,
            "Bảng điều khiển": self.dashboard_page,
            "Chuẩn bị chạy": self.prep_page,
            "Máy": self.machine_page,
            "Hồ sơ máy": self.profile_page,
            "Console & vị trí": self.tools_page,
            "SimLab": self.simlab_page,
            "Hiệu chuẩn": self.calibration_page,
            "Thư viện": self.library_page,
            "Feeder": self.feeder_page,
            "Job": self.job_page,
            "Chạy": self.run_page,
            "Bảo trì": self.maintenance_page,
            "Báo cáo": self.reports_page,
            "Trợ giúp": self.help_page,
        }
        for title, _ in SIDEBAR_ITEMS:
            self.pages.addWidget(page_widgets[title])
        self.sidebar.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.sidebar.setCurrentRow(0)
        self.job_page.confirm = self._confirm
        self.prep_page.confirm = self._confirm
        self.run_page.confirm = self._confirm
        self.profile_page.confirm = self._confirm
        self.tools_page.confirm = self._confirm
        self.operation_page.confirm = self._confirm
        self.settings_page.confirm = self._confirm
        self.profile_page.activate_requested.connect(self.request_profile)
        self.profile_page.profiles_changed.connect(self._fill_profile_combo)
        self.prep_page.navigate.connect(self.open_page)
        self.prep_page.readiness_changed.connect(self._on_readiness)
        self._on_readiness(self.prep_page.readiness)
        self._wire_machine_page()
        self._wire_dashboard_page()
        self._maintenance_timer = QTimer(self)
        self._maintenance_timer.setInterval(MAINTENANCE_CHECK_MS)
        self._maintenance_timer.timeout.connect(self.check_maintenance)
        self._maintenance_timer.start()
        self.sidebar.currentRowChanged.connect(lambda _row: self.check_maintenance())
        self.check_maintenance()
        for page in self.operator_pages():
            make_touch_friendly(page)
        layout.addWidget(self.sidebar, 1)
        # Pages larger than a 1366x768 screen scroll instead of growing the window.
        self.page_scroll = QScrollArea(central)
        self.page_scroll.setWidgetResizable(True)
        self.page_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.page_scroll.setWidget(self.pages)
        layout.addWidget(self.page_scroll, 9)
        self.setCentralWidget(central)
        self._build_status_bar()
        self._build_estop()
        self.settings_page.dark_theme_changed.connect(self.theme_button.setChecked)
        self.settings_page.large_font_changed.connect(self.font_button.setChecked)
        self.settings_page.open_profile.connect(lambda: self.open_page("Hồ sơ máy"))
        self.settings_page.restored.connect(self.message_label.setText)
        self.simlab_page.status_message.connect(self.message_label.setText)
        self.simlab_page.sim_status.connect(self.sim_label.setText)
        self.access.role_changed.connect(self._apply_role)
        self._apply_role(self.access.role)
        self.sidebar.heading_color = current_palette().muted

    def operator_pages(self) -> list[QWidget]:
        """Pages used on the shop floor; sized for touch screens."""
        return [
            self.dashboard_page,
            self.prep_page,
            self.job_page,
            self.run_page,
            self.maintenance_page,
            self.reports_page,
        ]

    def _apply_prefs_theme(self) -> None:
        palette = DARK if self.prefs.dark_theme else LIGHT
        apply_theme(QApplication.instance(), palette, self.prefs.font_scale)
        sidebar = getattr(self, "sidebar", None)
        if sidebar is not None:
            sidebar.heading_color = palette.muted
            sidebar.viewport().update()
        run_page = getattr(self, "run_page", None)
        if run_page is not None:
            run_page.refresh_theme()
        settings_page = getattr(self, "settings_page", None)
        if settings_page is not None:
            settings_page.refresh()

    def set_dark_theme(self, enabled: bool) -> None:
        """Switch between the light and dark theme and remember it."""
        if self.prefs.dark_theme != enabled:
            self.prefs.dark_theme = enabled
            save_prefs(self.prefs)
            self._apply_prefs_theme()
        if self.theme_button.isChecked() != enabled:
            self.theme_button.setChecked(enabled)
        self.theme_button.setText(self.tr("☀ Sáng") if enabled else self.tr("☾ Tối"))

    def set_large_font(self, enabled: bool) -> None:
        """Switch the app-wide large text on or off and remember it."""
        if self.prefs.large_font == enabled:
            return
        self.prefs.large_font = enabled
        save_prefs(self.prefs)
        self._apply_prefs_theme()
        if self.font_button.isChecked() != enabled:
            self.font_button.setChecked(enabled)

    def _startup_profile(self) -> MachineProfile:
        """The last used profile, or SimLab when it is missing or broken."""
        name = self.prefs.active_profile or SIMLAB_PROFILE_NAME
        try:
            return self.profile_store.load(name)
        except PnpError:
            return self.profile_store.load(SIMLAB_PROFILE_NAME)

    def _fill_profile_combo(self) -> None:
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItems(self.profile_store.names())
        self.profile_combo.setCurrentText(self.profile.name)
        self.profile_combo.blockSignals(False)

    def request_profile(self, name: str) -> bool:
        """Switch profile after confirmation; refused while a job runs or the machine moves."""
        if name == self.profile.name:
            return False
        if self.job_runner.running() or self.controller.state.value not in (
            "DISCONNECTED",
            "CONNECTED",
            "IDLE",
        ):
            self.message_label.setText(self.tr("Không đổi hồ sơ khi máy đang chạy hoặc đang lỗi"))
            self._fill_profile_combo()
            return False
        if not self._confirm(
            "Đổi hồ sơ máy",
            f"Đổi sang hồ sơ {name!r}? Máy sẽ được ngắt kết nối an toàn (tắt van) trước.",
        ):
            self._fill_profile_combo()
            return False
        return self.switch_profile(name)

    @property
    def profile_switching(self) -> bool:
        """True while a profile or port change waits for the controller."""
        return self._pending_switch is not None

    def switch_profile(self, name: str) -> bool:
        """Start a safe switch: the controller disconnects and rebuilds in its own thread.

        Returns True when the switch was started; the UI is updated when it completes
        (``profile_switched`` is emitted), so the window never blocks on the machine.
        """
        if self.profile_switching:
            self.message_label.setText("Đang chuyển hồ sơ, chờ xong đã")
            return False
        try:
            profile = self.profile_store.load(name)
        except PnpError as exc:
            self.message_label.setText(str(exc))
            self._fill_profile_combo()
            return False
        return self._start_reconfigure(profile, f"Đang chuyển sang hồ sơ {name}…")

    def _start_reconfigure(self, profile: MachineProfile, busy_text: str) -> bool:
        driver, cfg = build_machine(profile, self.context)
        future = self.controller.reconfigure(driver, cfg)
        token = object()
        self._pending_switch = (token, profile, driver, cfg, future)
        self._set_switch_busy(True, busy_text)
        future.add_done_callback(
            lambda f: self._reconfigured.emit(
                token, PnpError(ErrorCode.INTERNAL, "đã hủy") if f.cancelled() else f.exception()
            )
        )
        return True

    def cancel_profile_switch(self) -> bool:
        """Cancel a switch that the controller has not started yet."""
        if self._pending_switch is None:
            return False
        return self._pending_switch[4].cancel()

    def _set_switch_busy(self, busy: bool, text: str = "") -> None:
        self.profile_combo.setEnabled(not busy and self.access.role is Role.ENGINEER)
        self.operation_page.btn_connect.setEnabled(not busy)
        self.profile_page.setEnabled(not busy)
        if text:
            self.message_label.setText(text)

    def _on_reconfigured(self, token: object, error: object) -> None:
        pending = self._pending_switch
        if pending is None or pending[0] is not token:
            return
        self._pending_switch = None
        _token, profile, driver, cfg, _future = pending
        self._set_switch_busy(False)
        self.operation_page._update_buttons()
        if error is not None:
            self.message_label.setText(f"Không đổi được hồ sơ: {error}")
            self._fill_profile_combo()
            self.profile_switched.emit(False)
            return
        name = profile.name
        same_axes = [a.name for a in cfg.axes] == [a.name for a in self.cfg.axes]
        port_only = name == self.profile.name
        self.profile, self.driver, self.cfg = profile, driver, cfg
        self.job_runner.cfg = cfg
        self.prefs.active_profile = name
        save_prefs(self.prefs)
        self.profile_page.set_active(name)
        self.tools_page.set_profile(name)
        self.tools_page.set_tips([n.id for n in profile.nozzles], profile.tips)
        self.operation_page.refresh_profile()
        self.operation_page.set_camera_source(make_source(profile, self.context))
        self._fill_profile_combo()
        self.connection_label.setText(f"Driver: {profile.driver} · {name}")
        if not same_axes:
            self.rebuild_axis_ui()
        if port_only and profile.driver == "gcode":
            serial = profile.serial
            self.message_label.setText(f"Cổng {serial.port} @ {serial.baud} đã lưu vào hồ sơ {name}")
        else:
            note = "" if same_axes else " — đã dựng lại bảng trục"
            self.message_label.setText(f"Đang dùng hồ sơ {name}{note}")
        self.profile_switched.emit(True)

    def _real_machine_guard(self) -> bool:
        """First connection to a G-code machine this session: confirm, limit speed, dry run."""
        if self.profile.driver != "gcode" or self.profile.name in self._real_confirmed:
            return True
        if not self._confirm(
            "Máy thật",
            f"Hồ sơ {self.profile.name!r} điều khiển MÁY THẬT qua {self.profile.serial.port}.\n"
            f"Tốc độ sẽ giới hạn {int(REAL_MACHINE_SPEED_LIMIT * 100)} % và job đầu tiên chạy khô "
            "cho tới khi Kỹ sư gỡ. Kiểm tra không có vật cản và tay ở gần nút E-STOP. Kết nối?",
        ):
            return False
        self._real_confirmed.add(self.profile.name)
        self.controller.speed_limit = REAL_MACHINE_SPEED_LIMIT
        self.job_runner.options.dry_run = True
        self.run_page.check_dry.setChecked(True)
        self._update_speed_limit_ui()
        return True

    def lift_speed_limit(self) -> bool:
        """Engineer only: return to full speed after the first checks on a real machine."""
        if not self.access.role is Role.ENGINEER or self.controller.speed_limit >= 1.0:
            return False
        if not self._confirm("Gỡ giới hạn tốc độ", "Cho máy chạy 100 % tốc độ cấu hình?"):
            return False
        self.controller.speed_limit = 1.0
        self._update_speed_limit_ui()
        return True

    def _update_speed_limit_ui(self) -> None:
        limited = self.controller.speed_limit < 1.0
        self.speed_limit_button.setVisible(limited)
        self.speed_limit_button.setEnabled(self.access.role is Role.ENGINEER)
        self.speed_limit_button.setText(
            f"Tốc độ {int(self.controller.speed_limit * 100)} % — gỡ giới hạn"
        )

    def set_serial_port(self, port: str, baud: int) -> bool:
        """Store a new port/baud in the active G-code profile and rebuild the driver (async)."""
        if self.profile.driver != "gcode" or self.controller.state.value != "DISCONNECTED":
            return False
        if self.profile_switching:
            return False
        serial = self.profile.serial.model_copy(update={"port": port, "baud": baud})
        profile = self.profile.model_copy(update={"serial": serial})
        try:
            self.profile_store.save(profile)
        except PnpError as exc:
            self.message_label.setText(str(exc))
            return False
        return self._start_reconfigure(profile, f"Đang đổi cổng sang {port} @ {baud}…")

    def _save_operator(self) -> None:
        name = self.operator_edit.text().strip()
        if name != self.prefs.operator_name:
            self.prefs.operator_name = name
            save_prefs(self.prefs)

    def _on_job_started(self, _steps: object) -> None:
        self._job_started_at = datetime.now()

    def _on_job_finished(self, success: bool, message: str) -> JobRecord | None:
        """Append the finished job to the shift log and refresh the Reports page."""
        if self._job_started_at is None:
            return None
        total, placed, errors = self.run_page.job_summary()
        role = "Kỹ sư" if self.access.role is Role.ENGINEER else "Vận hành"
        record = make_record(
            self._job_started_at,
            datetime.now(),
            self.operator_edit.text(),
            role,
            total,
            placed,
            errors,
            success,
            message,
        )
        self._job_started_at = None
        try:
            append_record(record)
        except OSError:
            self.message_label.setText(self.tr("Không ghi được nhật ký ca"))
            return record
        self.reports_page.refresh_shift_log()
        return record

    def check_maintenance(self) -> str:
        """Update the dashboard maintenance reminder; returns its text."""
        statuses = self.maintenance_page.schedule(self.prefs.maintenance_warn_ratio)
        text = reminder_text(statuses)
        self.dashboard_page.set_maintenance_reminder(text)
        return text

    def _on_readiness(self, readiness: Readiness) -> None:
        reason = "; ".join(f"{s.title}: {s.detail}" for s in readiness.blocking())
        self.run_page.set_checks(readiness.ready, reason)
        self.operation_page.set_checks(readiness.ready, reason)

    def _confirm(self, title: str, text: str) -> bool:
        return ask_confirmation(self, title, text)

    def _apply_role(self, role: Role) -> None:
        """Show only the pages the current role may open."""
        engineer = role is Role.ENGINEER
        self.run_page.set_allow_override(engineer)
        if hasattr(self, "speed_limit_button"):
            self._update_speed_limit_ui()
        self.profile_combo.setEnabled(engineer)
        for row in range(self.sidebar.count()):
            item = self.sidebar.item(row)
            item.setHidden(not self.access.can_open(item.text()))
        current = self.sidebar.currentItem()
        if current is None or current.isHidden():
            self.sidebar.setCurrentRow(0)
        self.sidebar.relayout()
        self.mode_button.setText(
            self.tr("Kỹ sư · Khóa") if engineer else self.tr("Mở khóa Kỹ sư")
        )
        self.mode_button.setToolTip(
            self.tr("Quay về chế độ vận hành") if engineer else self.tr("Nhập PIN để vào chế độ kỹ sư")
        )

    def _on_mode_clicked(self) -> None:
        if self.access.role is Role.ENGINEER:
            self.access.lock()
            return
        pin, ok = QInputDialog.getText(
            self,
            self.tr("Chế độ kỹ sư"),
            self.tr("Nhập PIN:"),
            QLineEdit.EchoMode.Password,
        )
        if ok and not self.access.unlock(pin):
            QMessageBox.warning(self, self.tr("Chế độ kỹ sư"), self.tr("PIN không đúng"))
        elif ok and uses_factory_pin(self.prefs.engineer_pin_hash):
            self.message_label.setText(
                self.tr("⚠ Đang dùng PIN kỹ sư mặc định 1234 — đổi ngay ở trang Cài đặt")
            )
            self.open_page("Cài đặt")

    def _build_status_bar(self) -> None:
        bar = self.statusBar()
        self.connection_label = QLabel(f"Driver: {self.profile.driver} · {self.profile.name}", bar)
        self.state_label = QLabel(self.tr("Chưa kết nối"), bar)
        self.message_label = QLabel(self.tr("Sẵn sàng"), bar)
        self.sim_label = QLabel("t=0.00s", bar)
        self.position_labels: dict[str, QLabel] = {}
        bar.addWidget(self.connection_label)
        bar.addWidget(self.state_label)
        bar.addWidget(self.message_label, 1)
        self._add_status_positions()
        bar.addPermanentWidget(self.sim_label)

    def _add_status_positions(self) -> None:
        bar = self.statusBar()
        for label in self.position_labels.values():
            bar.removeWidget(label)
            label.deleteLater()
        self.position_labels = {}
        for index, axis in enumerate(self.cfg.axes):
            label = QLabel(f"{axis.name}: 0.000", bar)
            self.position_labels[axis.name] = label
            bar.insertPermanentWidget(index, label)

    def _wire_machine_page(self) -> None:
        self.machine_page.confirm_home = lambda: self._confirm(
            "Home", "Home máy? Các trục sẽ chuyển động về điểm gốc."
        )

    def _wire_dashboard_page(self) -> None:
        self.dashboard_page.open_simlab.connect(self._open_simlab_page)
        self.dashboard_page.open_error_history.connect(self.open_error_history)
        self.dashboard_page.open_maintenance.connect(lambda: self.open_page("Bảo trì"))

    def _replace_page(self, old: QWidget, new: QWidget) -> None:
        index = self.pages.indexOf(old)
        current = self.pages.currentIndex()
        self.pages.insertWidget(index, new)
        self.pages.removeWidget(old)
        old.deleteLater()
        self.pages.setCurrentIndex(current)

    def rebuild_axis_ui(self) -> None:
        """Rebuild every per-axis widget after a profile with another axis set was activated."""
        new_block = self._build_position_block(self.header_toolbar)
        old_action = self._position_action
        self._position_action = self.header_toolbar.insertWidget(old_action, new_block)
        self.header_toolbar.removeAction(old_action)
        self._add_status_positions()
        machine_page = MachinePage(self.controller, self.cfg, self.bridge, self.pages)
        self._replace_page(self.machine_page, machine_page)
        self.machine_page = machine_page
        self._wire_machine_page()
        dashboard = DashboardPage(self.controller, self.bridge, self.context, self.cfg, self.pages)
        self._replace_page(self.dashboard_page, dashboard)
        self.dashboard_page = dashboard
        self._wire_dashboard_page()
        make_touch_friendly(dashboard)
        self.check_maintenance()
        self._last_position = {}

    def _build_estop(self) -> None:
        self.estop_button = QPushButton(self.tr("E-STOP"), self)
        self.estop_button.setObjectName("danger")
        self.estop_button.setToolTip(
            self.tr("Dừng khẩn cấp (Esc): chốt trạng thái và tắt mọi van")
        )
        self.estop_button.setMinimumSize(180, 56)
        self.estop_button.setStyleSheet("font-size: 20px;")
        self.estop_button.clicked.connect(self._on_estop)
        self.mode_button = QPushButton(self)
        self.mode_button.setMinimumHeight(48)
        self.mode_button.clicked.connect(self._on_mode_clicked)
        toolbar = self.addToolBar(self.tr("An toàn"))
        toolbar.setMovable(False)
        toolbar.addWidget(self.estop_button)
        toolbar.addWidget(self._build_state_chip(toolbar))
        self.header_toolbar = toolbar
        self._position_action = toolbar.addWidget(self._build_position_block(toolbar))
        spacer = QWidget(toolbar)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)
        self.profile_combo = QComboBox(self)
        self.profile_combo.setMinimumSize(140, 48)
        self.profile_combo.setToolTip(self.tr("Hồ sơ máy đang dùng (Kỹ sư mới đổi được)"))
        self._fill_profile_combo()
        self.profile_combo.activated.connect(
            lambda _i: self.request_profile(self.profile_combo.currentText())
        )
        toolbar.addWidget(QLabel(self.tr("Máy:"), self))
        toolbar.addWidget(self.profile_combo)
        self.operator_edit = QLineEdit(self.prefs.operator_name, self)
        self.operator_edit.setPlaceholderText(self.tr("Người vận hành"))
        self.operator_edit.setMaxLength(40)
        self.operator_edit.setMinimumSize(130, 48)
        self.operator_edit.setMaximumWidth(170)
        self.operator_edit.setToolTip(self.tr("Tên ghi vào nhật ký ca cho mỗi job"))
        self.operator_edit.editingFinished.connect(self._save_operator)
        toolbar.addWidget(self.operator_edit)
        self.font_button = QPushButton(self.tr("A+"), self)
        self.font_button.setCheckable(True)
        self.font_button.setChecked(self.prefs.large_font)
        self.font_button.setMinimumHeight(48)
        self.font_button.setToolTip(self.tr("Phóng to chữ toàn ứng dụng (lưu lại cho lần sau)"))
        self.font_button.toggled.connect(self.set_large_font)
        toolbar.addWidget(self.font_button)
        self.theme_button = QPushButton(self)
        self.theme_button.setCheckable(True)
        self.theme_button.setMinimumHeight(48)
        self.theme_button.setToolTip(self.tr("Chuyển giao diện sáng / tối (lưu lại cho lần sau)"))
        self.theme_button.toggled.connect(self.set_dark_theme)
        toolbar.addWidget(self.theme_button)
        self.set_dark_theme(self.prefs.dark_theme)
        toolbar.addWidget(self.mode_button)
        self.speed_limit_button = QPushButton(self)
        self.speed_limit_button.setMinimumHeight(48)
        self.speed_limit_button.setToolTip(self.tr("Máy thật đang chạy tốc độ giới hạn; Kỹ sư gỡ"))
        self.speed_limit_button.clicked.connect(self.lift_speed_limit)
        self.speed_limit_button.setVisible(False)
        toolbar.addWidget(self.speed_limit_button)
        self.estop_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self.estop_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self.estop_shortcut.activated.connect(self._on_estop)

    def _build_state_chip(self, parent: QWidget) -> QLabel:
        """Big coloured machine-state chip in the header."""
        self.state_chip = QLabel(parent)
        self.state_chip.setObjectName("stateChip")
        self.state_chip.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.state_chip.setMinimumSize(170, 56)
        self._set_state_chip("DISCONNECTED")
        return self.state_chip

    def _set_state_chip(self, state: str) -> None:
        self.state_chip.setText(STATE_LABELS.get(state, state))
        self.state_chip.setToolTip(f"Trạng thái máy: {state}")
        color = STATE_COLORS.get(state, "#888888")
        self.state_chip.setStyleSheet(
            f"#stateChip {{ background: {color}; color: white; font-size: 22px;"
            " font-weight: bold; border-radius: 8px; padding: 6px 18px; }"
        )

    def _build_position_block(self, parent: QWidget) -> QFrame:
        """Axis positions as a compact block of large monospace numbers."""
        block = QFrame(parent)
        block.setObjectName("positionBlock")
        grid = QGridLayout(block)
        grid.setContentsMargins(12, 2, 12, 2)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(0)
        self.header_position_labels: dict[str, QLabel] = {}
        for column, axis in enumerate(self.cfg.axes):
            name = QLabel(axis.name, block)
            name.setObjectName("axisName")
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            value = QLabel(format_position(0.0), block)
            value.setObjectName("axisValue")
            value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            value.setMinimumWidth(84)
            row, pair = divmod(column, HEADER_AXES_PER_ROW)
            grid.addWidget(name, row, pair * 2)
            grid.addWidget(value, row, pair * 2 + 1)
            self.header_position_labels[axis.name] = value
        block.setStyleSheet(
            "#positionBlock QLabel#axisName { font-size: 12px; font-weight: bold; }"
            "#positionBlock QLabel#axisValue { font-family: Consolas, 'Courier New', monospace;"
            " font-size: 17px; font-weight: bold; }"
        )
        block.setToolTip("Vị trí các trục (mm)")
        return block

    def open_page(self, title: str) -> None:
        """Switch the sidebar to a page by its title."""
        titles = [self.sidebar.item(i).text() for i in range(self.sidebar.count())]
        if title in titles:
            self.sidebar.setCurrentRow(titles.index(title))

    def _open_simlab_page(self) -> None:
        """Switch the sidebar to the SimLab page."""
        self.open_page("SimLab")

    def open_help(self, code: str = "") -> None:
        """Open the help page at the guide for an error code."""
        self.open_page("Trợ giúp")
        self.help_page.show_error(code)

    def open_error_history(self) -> None:
        """Open the help page with the recent error list."""
        self.open_page("Trợ giúp")
        self.help_page.show_history()

    def _on_estop(self) -> None:
        self.controller.estop()

    def _on_state_changed(self, state: str) -> None:
        self.estop_banner.set_state(state)
        label = STATE_LABELS.get(state, state)
        self.state_label.setText(f"{label} ({state})")
        color = STATE_COLORS.get(state, "#888888")
        self.state_label.setStyleSheet(f"color: {color}; font-weight: bold;")
        self._set_state_chip(state)
        if state in CONNECTED_STATES:
            self.connection_label.setText(self.tr("Đã kết nối"))
        elif state == "DISCONNECTED":
            self.connection_label.setText(self.tr("Chưa kết nối"))

    def _on_position_changed(self, position: dict[str, float]) -> None:
        self._last_position.update(position)
        for name, label in self.position_labels.items():
            if name in position:
                label.setText(f"{name}: {position[name]:.3f}")
        for name, label in self.header_position_labels.items():
            if name in position:
                label.setText(format_position(position[name]))

    def _on_error(self, code: str, detail: str) -> None:
        """Show the error in a non-modal box; never block the event loop.

        A modal dialog opened from a queued signal can fire during teardown and
        crash the process, so the box is shown non-modally and only while the
        window is actually visible (the machine log always keeps the error).
        """
        self.error_history.add(code, detail)
        self.help_page.refresh_history()
        try:
            info = ERROR_CATALOG[ErrorCode(code)]
        except (KeyError, ValueError):
            title = self.tr("Lỗi")
            message = f"{code}: {detail}"
        else:
            title = info.title_vi
            message = (
                f"{info.title_vi}\n\n{self.tr('Nguyên nhân')}: {info.cause_vi}\n"
                f"{self.tr('Cách khắc phục')}: {info.fix_vi}\n\n{detail}"
            )
        if not self.isVisible():
            return
        previous = getattr(self, "_error_box", None)
        if previous is not None and not sip.isdeleted(previous):
            previous.close()
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Critical)
        box.setWindowTitle(title)
        box.setText(message)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        box.setStandardButtons(QMessageBox.StandardButton.Close)
        guide = box.addButton(self.tr("Xem hướng dẫn"), QMessageBox.ButtonRole.ActionRole)
        guide.clicked.connect(lambda _=False, c=code: self.open_help(c))
        self.error_guide_button = guide
        box.show()
        self._error_box = box

    def closeEvent(self, event: QCloseEvent) -> None:
        self.job_runner.stop()
        self.controller.stop()  # fails pending and later commands: the job thread ends
        if not self.job_runner.join(2.0):
            logger.warning("job thread still alive after close")
        self.simlab_page.stop()
        self.run_page.stop()
        self.prep_page.stop()
        self.tools_page.detach()
        self.operation_page.detach()
        self._maintenance_timer.stop()
        self.bridge.close()
        super().closeEvent(event)
