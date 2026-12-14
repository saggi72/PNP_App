"""Component palette with drag and drop onto the canvas."""
from __future__ import annotations

from PyQt6.QtCore import QMimeData, Qt
from PyQt6.QtGui import QDrag
from PyQt6.QtWidgets import QTreeWidget, QTreeWidgetItem

from pnp_simlab.ui.canvas import MIME_TYPE
from pnp_simlab.ui.items import KIND_LABELS

PALETTE_GROUPS: dict[str, list[str]] = {
    "Máy": ["work_area", "gantry", "head", "nozzle_tip", "vacuum_pump", "safety"],
    "Camera": ["camera_top", "camera_bottom"],
    "Cấp liệu": ["feeder_rail", "tape_feeder", "strip_feeder", "ic_tray"],
    "Bàn và trạm": ["pcb_table", "nozzle_changer", "reject_bin"],
}

TOOLTIPS = {
    "work_area": "Mặt bàn máy: kích thước X/Y và gốc tọa độ. Đúng một vùng.",
    "gantry": "Gantry XY: hành trình, tốc độ, gia tốc, backlash và nhiễu vị trí.",
    "head": "Đầu máy: số nozzle 1-4, offset từng nozzle, hành trình Z, tốc độ xoay.",
    "nozzle_tip": "Nozzle tip Juki 501-505: đường kính, độ đảo, gắn trên đầu máy hoặc trong trạm thay.",
    "vacuum_pump": "Bơm chân không: áp khi hút có linh kiện, hút hở, khi tắt, nhiễu và tốc độ rò.",
    "safety": "Nút E-STOP và công tắc cửa, bật/tắt được lúc đang chạy.",
    "camera_top": "Camera gắn đầu máy: độ phân giải, µm/pixel, méo ống kính, nhiễu, độ sáng, lệch lắp.",
    "camera_bottom": "Camera cố định trên bàn: nhìn từ dưới lên nozzle và linh kiện.",
    "feeder_rail": "Thanh gá feeder: vị trí, số slot, bước slot. Feeder tự bám vào slot khi thả.",
    "tape_feeder": "Feeder băng 8/12/16/24 mm, bước 1/2/4/8 mm: mã linh kiện, số lượng, xác suất kẹt.",
    "strip_feeder": "Feeder dải: hàng x cột, bước, linh kiện và số lượng.",
    "ic_tray": "Khay IC: hàng x cột, bước X/Y, linh kiện và số lượng.",
    "pcb_table": "Bàn PCB: kích thước board, 2-3 fiducial, danh sách vị trí đặt.",
    "nozzle_changer": "Trạm thay nozzle: vị trí, kích thước, số ô chứa tip dự phòng.",
    "reject_bin": "Hộp bỏ lỗi: vị trí, kích thước, số ô cho linh kiện hỏng.",
}


class PaletteWidget(QTreeWidget):
    """Grouped component palette; drag an entry onto the canvas to add it."""

    def __init__(self, parent: object = None) -> None:
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setToolTip("Kéo một linh kiện vào mặt bằng để thêm vào layout")
        for group, kinds in PALETTE_GROUPS.items():
            group_item = QTreeWidgetItem([group])
            self.addTopLevelItem(group_item)
            for kind in kinds:
                child = QTreeWidgetItem([KIND_LABELS[kind]])
                child.setData(0, Qt.ItemDataRole.UserRole, kind)
                child.setToolTip(0, TOOLTIPS.get(kind, ""))
                group_item.addChild(child)
            group_item.setExpanded(True)

    def startDrag(self, supported_actions: Qt.DropAction) -> None:
        item = self.currentItem()
        if item is None:
            return
        kind = item.data(0, Qt.ItemDataRole.UserRole)
        if not kind:
            return
        mime = QMimeData()
        mime.setData(MIME_TYPE, str(kind).encode("utf-8"))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)
