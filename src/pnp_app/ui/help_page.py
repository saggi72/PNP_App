"""Help page: version, shortcuts and documentation links."""
from __future__ import annotations

from PyQt6.QtWidgets import QLabel, QTextBrowser, QVBoxLayout, QWidget

from pnp_studio import __version__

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


class HelpPage(QWidget):
    """Static help: version, shortcuts and documentation links."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        title = QLabel(f"Trợ giúp — phiên bản {__version__}", self)
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        layout.addWidget(title)
        browser = QTextBrowser(self)
        browser.setHtml(HELP_HTML)
        layout.addWidget(browser, 1)
