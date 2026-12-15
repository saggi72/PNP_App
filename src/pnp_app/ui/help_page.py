"""Help page: version, shortcuts, documentation links, error guide and history."""
from __future__ import annotations

import html

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QGroupBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from pnp_app.error_history import ErrorHistory
from pnp_studio import __version__
from pnp_studio.core.errors import ERROR_CATALOG

MAX_SHOWN = 50

HELP_HTML = """
<h2>MS PnP Studio — SimLab</h2>
<p>Một cửa sổ gộp điều khiển máy và bàn giả lập SimLab.</p>

<h3>Phím tắt</h3>
<table cellpadding="4">
<tr><td><b>Ctrl+N</b></td><td>Layout mới</td></tr>
<tr><td><b>Ctrl+O</b></td><td>Mở layout</td></tr>
<tr><td><b>Ctrl+S</b></td><td>Lưu layout</td></tr>
<tr><td><b>Ctrl+Z / Ctrl+Y</b></td><td>Hoàn tác / Làm lại</td></tr>
</table>

<h3>Luồng cơ bản</h3>
<ol>
<li>Trang <b>Máy</b>: Kết nối → Home → jog từng trục.</li>
<li>Trang <b>SimLab</b>: bật server, chạy mô phỏng, xem tab 3D.</li>
<li>Nút <b>E-STOP</b> đỏ luôn hiển thị ở thanh công cụ.</li>
</ol>

<h3>Tài liệu</h3>
<ul>
<li>docs/user/unified_app.md — hướng dẫn app thống nhất</li>
<li>docs/user/simlab.md — bàn giả lập</li>
<li>docs/user/simlab_3d.md — tab 3D</li>
<li>docs/dev/architecture.md — kiến trúc</li>
</ul>

<h3>Trạng thái</h3>
<p>Camera, hiệu chuẩn tự động, feeder và job đang ở mức cơ bản; các trang còn lại
trong thanh bên đã có giao diện và lưu dữ liệu cục bộ.</p>
"""


def errors_html() -> str:
    """Help section listing every catalogued error with an anchor per code."""
    rows = []
    for code, info in ERROR_CATALOG.items():
        rows.append(
            f'<h4><a name="{code.value}"></a>{code.value} — {html.escape(info.title_vi)}</h4>'
            f"<p><b>Nguyên nhân:</b> {html.escape(info.cause_vi)}<br>"
            f"<b>Cách khắc phục:</b> {html.escape(info.fix_vi)}</p>"
        )
    return '<h3><a name="errors"></a>Lỗi thường gặp</h3>' + "".join(rows)


class HelpPage(QWidget):
    """Help text, the error guide and the recent error history."""

    def __init__(
        self, parent: QWidget | None = None, history: ErrorHistory | None = None
    ) -> None:
        super().__init__(parent)
        self.history = history
        layout = QVBoxLayout(self)
        title = QLabel(f"Trợ giúp — phiên bản {__version__}", self)
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(title)
        self.browser = QTextBrowser(self)
        self.browser.setHtml(HELP_HTML + errors_html())
        layout.addWidget(self.browser, 3)
        self.history_box = QGroupBox("Lịch sử lỗi (mới nhất trên cùng)", self)
        box_layout = QVBoxLayout(self.history_box)
        self.history_list = QListWidget(self.history_box)
        self.history_list.itemActivated.connect(self._open_history_item)
        self.history_list.itemClicked.connect(self._open_history_item)
        box_layout.addWidget(self.history_list)
        layout.addWidget(self.history_box, 1)
        self.refresh_history()

    def show_error(self, code: str) -> None:
        """Scroll the guide to an error code (or the error section)."""
        known = {c.value for c in ERROR_CATALOG}
        self.browser.scrollToAnchor(code if code in known else "errors")

    def show_history(self) -> None:
        """Refresh and focus the error history list."""
        self.refresh_history()
        self.history_list.setFocus()

    def refresh_history(self) -> None:
        """Reload the list from the shared error history."""
        self.history_list.clear()
        if self.history is None:
            return
        records = self.history.recent(MAX_SHOWN)
        if not records:
            self.history_list.addItem("Chưa có lỗi nào")
            return
        for record in records:
            item = QListWidgetItem(record.summary())
            item.setData(Qt.ItemDataRole.UserRole, record.code)
            self.history_list.addItem(item)

    def _open_history_item(self, item: QListWidgetItem) -> None:
        code = item.data(Qt.ItemDataRole.UserRole)
        if code:
            self.show_error(str(code))
