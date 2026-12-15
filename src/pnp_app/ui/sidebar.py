"""Grouped sidebar: page items under non-selectable group headings, with glyph icons.

The headings are painted by a delegate above the first visible item of each
group, so every list row is still exactly one page (row ``i`` = page ``i``).
A group whose items are all hidden (role filter) shows no heading.
"""
from __future__ import annotations

from PyQt6.QtCore import QModelIndex, QPoint, QRect, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QIcon, QMouseEvent, QPainter, QPixmap
from PyQt6.QtWidgets import (
    QListWidget,
    QListWidgetItem,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

GROUP_ROLE = Qt.ItemDataRole.UserRole + 1
HEADER_HEIGHT = 28
ICON_SIZE = 24

# (group heading, [(page title, tooltip)]) in display order.
SIDEBAR_GROUPS: list[tuple[str, list[tuple[str, str]]]] = [
    (
        "Vận hành",
        [
            ("Bảng điều khiển", "Trang tổng quan: trạng thái máy, tiến độ job và cảnh báo."),
            ("Vận hành", "Màn hình vận hành chính: bản đồ máy, danh sách linh kiện, DRO, jog."),
            ("Chuẩn bị chạy", "Các bước trước khi chạy: kết nối, home, feeder, hiệu chuẩn, job."),
            ("Job", "Tạo và quản lý job gắp-đặt từ file CAD/BOM."),
            ("Chạy", "Chạy, tạm dừng và theo dõi job."),
        ],
    ),
    (
        "Chuẩn bị",
        [
            ("Feeder", "Cấu hình feeder, vị trí và kiểm tra băng linh kiện."),
            ("Hiệu chuẩn", "Hiệu chuẩn camera, nozzle offset và hệ tọa độ."),
            ("Thư viện", "Thư viện linh kiện, footprint và package."),
        ],
    ),
    (
        "Bảo trì & báo cáo",
        [
            ("Bảo trì", "Lịch bảo trì, kiểm tra và nhật ký máy."),
            ("Báo cáo", "Báo cáo năng suất, lỗi và nhật ký ca."),
        ],
    ),
    (
        "Kỹ thuật",
        [
            ("Máy", "Kết nối, home, jog và điều khiển van, cảm biến."),
            ("Hồ sơ máy", "Hồ sơ máy PnP: driver, cổng serial, firmware, trục, nozzle, van."),
            ("Console & vị trí", "Console G-code, macro và các vị trí đã lưu của máy."),
            ("SimLab", "Bàn giả lập: mặt bằng 2D, view 3D, engine và server."),
            ("Cài đặt", "Giao diện, nhắc bảo trì, PIN kỹ sư, sao lưu và khôi phục dữ liệu."),
        ],
    ),
    ("Trợ giúp", [("Trợ giúp", "Hướng dẫn sử dụng, lỗi thường gặp và phiên bản.")]),
]

# One glyph per page; drawn on a coloured rounded square (no image assets).
SIDEBAR_GLYPHS: dict[str, str] = {
    "Bảng điều khiển": "⌂",
    "Vận hành": "✥",
    "Cài đặt": "⚙",
    "Chuẩn bị chạy": "✓",
    "Job": "≡",
    "Chạy": "▶",
    "Feeder": "◫",
    "Hiệu chuẩn": "◎",
    "Thư viện": "▤",
    "Bảo trì": "✚",
    "Báo cáo": "▦",
    "Máy": "⚙",
    "Hồ sơ máy": "☰",
    "Console & vị trí": ">",
    "SimLab": "◈",
    "Trợ giúp": "?",
}

GROUP_COLORS: dict[str, str] = {
    "Vận hành": "#1565c0",
    "Chuẩn bị": "#00897b",
    "Bảo trì & báo cáo": "#6d4c41",
    "Kỹ thuật": "#5e35b1",
    "Trợ giúp": "#546e7a",
}


def glyph_icon(glyph: str, color: str, size: int = ICON_SIZE) -> QIcon:
    """A white glyph on a rounded coloured square."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawRoundedRect(0, 0, size, size, size * 0.25, size * 0.25)
    font = QFont()
    font.setPixelSize(int(size * 0.62))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor("white"))
    painter.drawText(QRect(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, glyph)
    painter.end()
    return QIcon(pixmap)


class _GroupDelegate(QStyledItemDelegate):
    """Paints a group heading above the first visible item of each group."""

    def __init__(self, sidebar: GroupedSidebar) -> None:
        super().__init__(sidebar)
        self._sidebar = sidebar

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        size = super().sizeHint(option, index)
        if self._sidebar.heading_for_row(index.row()):
            size.setHeight(size.height() + HEADER_HEIGHT)
        return size

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        heading = self._sidebar.heading_for_row(index.row())
        if not heading:
            plain = QStyleOptionViewItem(option)
            plain.state &= ~QStyle.StateFlag.State_HasFocus
            super().paint(painter, plain, index)
            return
        rect = QRect(option.rect)
        head = QRect(rect.left() + 6, rect.top(), rect.width() - 6, HEADER_HEIGHT)
        painter.save()
        font = QFont(option.font)
        font.setBold(True)
        font.setPointSizeF(max(font.pointSizeF() * 0.8, 7.0))
        painter.setFont(font)
        painter.setPen(QColor(self._sidebar.heading_color))
        painter.drawText(
            head, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, heading.upper()
        )
        painter.restore()
        item_option = QStyleOptionViewItem(option)
        item_option.rect = QRect(
            rect.left(), rect.top() + HEADER_HEIGHT, rect.width(), rect.height() - HEADER_HEIGHT
        )
        item_option.state &= ~QStyle.StateFlag.State_HasFocus
        super().paint(painter, item_option, index)


class GroupedSidebar(QListWidget):
    """List of page items grouped under painted, non-selectable headings."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.heading_color = "#4b5563"
        self.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.setItemDelegate(_GroupDelegate(self))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)  # full title stays in the tooltip

    def add_page(self, title: str, tooltip: str, group: str) -> QListWidgetItem:
        """Append one page item belonging to ``group``."""
        item = QListWidgetItem(title)
        item.setToolTip(tooltip)
        item.setData(GROUP_ROLE, group)
        item.setIcon(glyph_icon(SIDEBAR_GLYPHS.get(title, "•"), GROUP_COLORS.get(group, "#546e7a")))
        self.addItem(item)
        return item

    def group_of(self, row: int) -> str:
        """Group name of a row ('' when out of range)."""
        item = self.item(row)
        return str(item.data(GROUP_ROLE) or "") if item is not None else ""

    def heading_for_row(self, row: int) -> str:
        """Group heading painted above ``row``, or '' when none."""
        item = self.item(row)
        if item is None or item.isHidden():
            return ""
        group = self.group_of(row)
        for previous in range(row - 1, -1, -1):
            other = self.item(previous)
            if other is not None and not other.isHidden():
                return "" if self.group_of(previous) == group else group
        return group

    def visible_headings(self) -> list[str]:
        """Headings currently shown, top to bottom."""
        return [h for h in (self.heading_for_row(r) for r in range(self.count())) if h]

    def relayout(self) -> None:
        """Recompute row heights after items were hidden or shown."""
        self.doItemsLayout()
        self.viewport().update()

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        """Clicks on a heading do not select the item below it."""
        if event is not None and self.is_heading_point(event.position().toPoint()):
            event.ignore()
            return
        super().mousePressEvent(event)

    def is_heading_point(self, point: QPoint) -> bool:
        """True when ``point`` (viewport coordinates) lies on a heading."""
        index = self.indexAt(point)
        if not index.isValid() or not self.heading_for_row(index.row()):
            return False
        return point.y() < self.visualRect(index).top() + HEADER_HEIGHT
