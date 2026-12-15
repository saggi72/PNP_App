"""Machine tools page (engineer): G-code console with macros, and saved positions."""
from __future__ import annotations

import threading
from collections.abc import Callable

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from pnp_app.machine_tools import (
    MachineTools,
    is_blocked,
    is_dangerous,
    load_tools,
    save_tools,
)
from pnp_app.ui.safety import Confirm, always_confirm
from pnp_studio.hal.gcode_driver import GcodeMotionDriver
from pnp_studio.services.machine_controller import MachineController

MAX_LOG_LINES = 2000
HISTORY_SIZE = 100


class ToolsPage(QWidget):
    """Console (G-code drivers only), macros and named positions of the active profile."""

    line_logged = pyqtSignal(str, str)
    reply_ready = pyqtSignal(str)

    def __init__(
        self, controller: MachineController, profile_name: str, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.controller = controller
        self.profile_name = profile_name
        self.tools: MachineTools = load_tools(profile_name)
        self.confirm: Confirm = always_confirm
        self.ask_name: Callable[[str], str | None] = self._ask_name
        self.history: list[str] = []
        self._history_index = 0
        self._driver: GcodeMotionDriver | None = None
        self.current_position: Callable[[], dict[str, float]] = controller.driver.get_position
        self._build_ui()
        self.line_logged.connect(self._append_log)
        self.reply_ready.connect(self.status.setText)
        self.attach_driver()
        self.refresh_lists()

    # -- layout -----------------------------------------------------------------
    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        console_box = QGroupBox("Console G-code", self)
        console = QVBoxLayout(console_box)
        self.log = QPlainTextEdit(console_box)
        self.log.setReadOnly(True)
        self.log.setFont(QFont("Consolas", 10))
        self.log.setMaximumBlockCount(MAX_LOG_LINES)
        console.addWidget(self.log, 1)
        row = QHBoxLayout()
        self.input = QLineEdit(console_box)
        self.input.setPlaceholderText("Nhập lệnh G-code, Enter để gửi (↑/↓: lịch sử)")
        self.input.returnPressed.connect(self.send_input)
        self.btn_send = QPushButton("Gửi", console_box)
        self.btn_send.clicked.connect(self.send_input)
        row.addWidget(self.input, 1)
        row.addWidget(self.btn_send)
        console.addLayout(row)
        self.status = QLabel("", console_box)
        self.status.setWordWrap(True)
        console.addWidget(self.status)
        macro_row = QHBoxLayout()
        self.macro_list = QListWidget(console_box)
        self.macro_list.setMaximumHeight(110)
        macro_buttons = QVBoxLayout()
        self.btn_run_macro = QPushButton("Chạy macro", console_box)
        self.btn_run_macro.clicked.connect(self.run_selected_macro)
        self.btn_save_macro = QPushButton("Lưu lịch sử thành macro", console_box)
        self.btn_save_macro.clicked.connect(self.save_history_as_macro)
        macro_buttons.addWidget(self.btn_run_macro)
        macro_buttons.addWidget(self.btn_save_macro)
        macro_row.addWidget(self.macro_list, 1)
        macro_row.addLayout(macro_buttons)
        console.addLayout(macro_row)
        layout.addWidget(console_box, 3)

        positions_box = QGroupBox("Vị trí đã lưu", self)
        positions = QVBoxLayout(positions_box)
        self.position_list = QListWidget(positions_box)
        positions.addWidget(self.position_list, 1)
        self.btn_goto = QPushButton("Đến vị trí", positions_box)
        self.btn_goto.setObjectName("primary")
        self.btn_goto.clicked.connect(self.goto_selected)
        self.btn_teach = QPushButton("Lưu vị trí hiện tại…", positions_box)
        self.btn_teach.clicked.connect(self.teach_current)
        self.btn_delete_position = QPushButton("Xóa vị trí", positions_box)
        self.btn_delete_position.clicked.connect(self.delete_selected_position)
        for button in (self.btn_goto, self.btn_teach, self.btn_delete_position):
            button.setMinimumHeight(48)
            positions.addWidget(button)
        layout.addWidget(positions_box, 2)

    def _ask_name(self, default: str) -> str | None:
        text, ok = QInputDialog.getText(self, "Lưu vị trí", "Tên vị trí:", text=default)
        return text.strip() if ok and text.strip() else None

    # -- profile / driver -----------------------------------------------------------
    def set_profile(self, profile_name: str) -> None:
        """Load the positions and macros of another profile and re-attach the log."""
        self.profile_name = profile_name
        self.tools = load_tools(profile_name)
        self.attach_driver()
        self.refresh_lists()

    def attach_driver(self) -> None:
        """Listen to the console traffic of the current G-code driver (if any)."""
        if self._driver is not None and self._on_line in self._driver.listeners:
            self._driver.listeners.remove(self._on_line)
        driver = self.controller.driver
        self._driver = driver if isinstance(driver, GcodeMotionDriver) else None
        if self._driver is not None:
            self._driver.listeners.append(self._on_line)
            self.status.setText(f"Firmware: {self._driver.flavor or 'theo cấu hình'}")
        else:
            self.status.setText("Console chỉ dùng với hồ sơ driver G-code (máy thật)")
        enabled = self._driver is not None
        for widget in (self.input, self.btn_send, self.btn_run_macro):
            widget.setEnabled(enabled)

    def detach(self) -> None:
        """Stop listening (window closing)."""
        if self._driver is not None and self._on_line in self._driver.listeners:
            self._driver.listeners.remove(self._on_line)
        self._driver = None

    def _on_line(self, direction: str, line: str) -> None:
        # Called from the driver's thread: hand over to the UI thread via a signal.
        self.line_logged.emit(direction, line)

    def _append_log(self, direction: str, line: str) -> None:
        self.log.appendPlainText(f"{direction} {line}")

    # -- console --------------------------------------------------------------------
    def send_line(self, line: str) -> bool:
        """Send one console line in the background; dangerous lines need confirmation."""
        line = line.strip()
        if not line or self._driver is None:
            return False
        if is_blocked(line, self.tools.blocked):
            self.reply_ready.emit(f"Lệnh {line!r} bị chặn (danh sách chặn của hồ sơ)")
            return False
        if is_dangerous(line) and not self.confirm(
            "Lệnh nguy hiểm", f"Lệnh {line!r} làm máy chuyển động hoặc đổi đầu ra. Gửi?"
        ):
            return False
        self.history.append(line)
        del self.history[:-HISTORY_SIZE]
        self._history_index = len(self.history)
        driver = self._driver
        threading.Thread(target=self._send_worker, args=(driver, line), daemon=True).start()
        return True

    def _send_worker(self, driver: GcodeMotionDriver, line: str) -> None:
        try:
            driver.send_raw(line)
        except Exception as exc:  # noqa: BLE001 - shown in the status line
            self.reply_ready.emit(f"Lỗi: {exc}")
        else:
            self.reply_ready.emit(f"OK: {line}")

    def send_input(self) -> None:
        if self.send_line(self.input.text()):
            self.input.clear()

    def keyPressEvent(self, event: object) -> None:  # history with up/down
        from PyQt6.QtCore import Qt
        from PyQt6.QtGui import QKeyEvent

        if isinstance(event, QKeyEvent) and self.input.hasFocus() and self.history:
            if event.key() == Qt.Key.Key_Up:
                self._history_index = max(self._history_index - 1, 0)
                self.input.setText(self.history[self._history_index])
                return
            if event.key() == Qt.Key.Key_Down:
                self._history_index = min(self._history_index + 1, len(self.history))
                text = "" if self._history_index == len(self.history) else self.history[
                    self._history_index
                ]
                self.input.setText(text)
                return
        super().keyPressEvent(event)  # type: ignore[arg-type]

    def run_macro(self, name: str) -> bool:
        """Send every line of a macro (one confirmation when any line is dangerous)."""
        lines = self.tools.macros.get(name, [])
        if not lines or self._driver is None:
            return False
        if any(is_blocked(line, self.tools.blocked) for line in lines):
            self.reply_ready.emit(f"Macro {name!r} có lệnh bị chặn, không chạy")
            return False
        if any(is_dangerous(line) for line in lines) and not self.confirm(
            "Macro", f"Macro {name!r} có lệnh làm máy chuyển động. Chạy?"
        ):
            return False
        driver = self._driver

        def worker() -> None:
            for line in lines:
                try:
                    driver.send_raw(line)
                except Exception as exc:  # noqa: BLE001 - stop at the first failure
                    self.reply_ready.emit(f"Macro dừng ở {line!r}: {exc}")
                    return
            self.reply_ready.emit(f"Macro {name!r} xong")

        threading.Thread(target=worker, daemon=True).start()
        return True

    def run_selected_macro(self) -> None:
        item = self.macro_list.currentItem()
        if item is not None:
            self.run_macro(item.text())

    def save_history_as_macro(self) -> str | None:
        """Store the console history as a macro."""
        if not self.history:
            return None
        name = self.ask_name(f"Macro {len(self.tools.macros) + 1}")
        if name is None:
            return None
        self.tools.macros[name] = list(self.history)
        save_tools(self.profile_name, self.tools)
        self.refresh_lists()
        return name

    # -- positions --------------------------------------------------------------------
    def refresh_lists(self) -> None:
        self.position_list.clear()
        for name, axes in self.tools.positions.items():
            coords = ", ".join(f"{axis}={value:.2f}" for axis, value in axes.items())
            self.position_list.addItem(f"{name}  ({coords})")
        self.macro_list.clear()
        self.macro_list.addItems(list(self.tools.macros))

    def _selected_position(self) -> str:
        row = self.position_list.currentRow()
        names = list(self.tools.positions)
        return names[row] if 0 <= row < len(names) else ""

    def goto(self, name: str) -> bool:
        """Move to a saved position (with confirmation; Z goes to safe height first)."""
        target = self.tools.positions.get(name)
        if not target:
            return False
        if not self.confirm("Đến vị trí", f"Đưa đầu máy tới {name!r}? Máy sẽ chuyển động."):
            return False
        future = self.controller.move_to(dict(target))
        future.add_done_callback(
            lambda f: self.reply_ready.emit(
                f"Đã tới {name}" if f.exception() is None else f"Không tới được {name}: {f.exception()}"
            )
        )
        return True

    def goto_selected(self) -> None:
        name = self._selected_position()
        if name:
            self.goto(name)

    def teach(self, name: str, position: dict[str, float]) -> None:
        """Store X/Y of ``position`` under ``name``."""
        self.tools.positions[name] = {
            axis: round(value, 3) for axis, value in position.items() if axis in ("X", "Y")
        }
        save_tools(self.profile_name, self.tools)
        self.refresh_lists()

    def teach_current(self) -> None:
        name = self.ask_name(self._selected_position() or "Vị trí mới")
        if name is None:
            return
        try:
            position = self.current_position()
        except Exception as exc:  # noqa: BLE001 - not connected yet
            self.status.setText(f"Không đọc được vị trí: {exc}")
            return
        self.teach(name, position)

    def delete_selected_position(self) -> None:
        name = self._selected_position()
        if name and self.confirm("Xóa vị trí", f"Xóa vị trí {name!r}?"):
            del self.tools.positions[name]
            save_tools(self.profile_name, self.tools)
            self.refresh_lists()
