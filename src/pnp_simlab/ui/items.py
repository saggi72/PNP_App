"""Canvas items for the layout components and their undo commands."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import QPointF
from PyQt6.QtGui import QBrush, QColor, QPen, QUndoCommand
from PyQt6.QtWidgets import QGraphicsItem, QGraphicsRectItem

from pnp_simlab.model.components import (
    CameraBottom,
    CameraTop,
    ComponentBase,
    FeederRail,
    Gantry,
    Head,
    ICTray,
    NozzleChanger,
    NozzleTip,
    PcbTable,
    RejectBin,
    Safety,
    StripFeeder,
    TapeFeeder,
    VacuumPump,
    WorkArea,
)

if TYPE_CHECKING:
    from pnp_simlab.ui.canvas import CanvasScene

KIND_LABELS = {
    "work_area": "Vùng làm việc",
    "gantry": "Gantry XY",
    "head": "Đầu máy",
    "nozzle_tip": "Nozzle tip",
    "camera_top": "Camera trên",
    "camera_bottom": "Camera dưới",
    "feeder_rail": "Thanh gá feeder",
    "tape_feeder": "Feeder băng",
    "strip_feeder": "Feeder dải",
    "ic_tray": "Khay IC",
    "pcb_table": "Bàn PCB",
    "nozzle_changer": "Trạm thay nozzle",
    "reject_bin": "Hộp bỏ lỗi",
    "vacuum_pump": "Bơm chân không",
    "safety": "An toàn",
}

KIND_COLORS = {
    "work_area": QColor(55, 55, 55),
    "gantry": QColor(90, 90, 150),
    "head": QColor(150, 90, 90),
    "nozzle_tip": QColor(160, 160, 160),
    "camera_top": QColor(80, 140, 140),
    "camera_bottom": QColor(80, 140, 140),
    "feeder_rail": QColor(120, 100, 60),
    "tape_feeder": QColor(150, 125, 70),
    "strip_feeder": QColor(130, 110, 80),
    "ic_tray": QColor(110, 100, 90),
    "pcb_table": QColor(60, 110, 60),
    "nozzle_changer": QColor(100, 100, 140),
    "reject_bin": QColor(140, 80, 80),
    "vacuum_pump": QColor(85, 85, 85),
    "safety": QColor(160, 60, 60),
}

COMPONENT_CLASSES: dict[str, type[ComponentBase]] = {
    "work_area": WorkArea,
    "gantry": Gantry,
    "head": Head,
    "nozzle_tip": NozzleTip,
    "camera_top": CameraTop,
    "camera_bottom": CameraBottom,
    "feeder_rail": FeederRail,
    "tape_feeder": TapeFeeder,
    "strip_feeder": StripFeeder,
    "ic_tray": ICTray,
    "pcb_table": PcbTable,
    "nozzle_changer": NozzleChanger,
    "reject_bin": RejectBin,
    "vacuum_pump": VacuumPump,
    "safety": Safety,
}


def create_component(
    kind: str, x_mm: float, y_mm: float, existing_ids: set[str]
) -> ComponentBase:
    """Create a component of the given kind with a fresh unique id."""
    cls = COMPONENT_CLASSES[kind]
    index = 1
    while f"{kind}_{index}" in existing_ids:
        index += 1
    return cls(id=f"{kind}_{index}", x_mm=x_mm, y_mm=y_mm)


class ComponentItem(QGraphicsRectItem):
    """One draggable component on the canvas; scene units are millimetres."""

    def __init__(self, component: ComponentBase) -> None:
        width = component.footprint_x_mm if component.footprint_x_mm > 0 else 20.0
        height = component.footprint_y_mm if component.footprint_y_mm > 0 else 20.0
        super().__init__(0.0, 0.0, width, height)
        self.component = component
        self._drag_start: QPointF | None = None
        self.setPos(component.x_mm, component.y_mm)
        self.setFlags(
            QGraphicsItem.GraphicsItemFlag.ItemIsMovable
            | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable
            | QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges
        )
        self.setBrush(QBrush(KIND_COLORS.get(component.kind, QColor(100, 100, 100))))
        self.setPen(QPen(QColor(220, 220, 220), 0.4))
        label = KIND_LABELS.get(component.kind, component.kind)
        self.setToolTip(f"{label} ({component.id})")

    def itemChange(self, change: QGraphicsItem.GraphicsItemChange, value: Any) -> Any:
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange:
            scene = self.scene()
            snap = getattr(scene, "snap_mm", 0.0) if scene is not None else 0.0
            if snap > 0.0:
                point = value
                return QPointF(
                    round(point.x() / snap) * snap,
                    round(point.y() / snap) * snap,
                )
        elif change == QGraphicsItem.GraphicsItemChange.ItemPositionHasChanged:
            self.component.x_mm = self.pos().x()
            self.component.y_mm = self.pos().y()
        return super().itemChange(change, value)

    def mousePressEvent(self, event: Any) -> None:
        self._drag_start = self.pos()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:
        super().mouseReleaseEvent(event)
        scene = self.scene()
        if self._drag_start is not None and self.pos() != self._drag_start and scene is not None:
            stack = getattr(scene, "undo_stack", None)
            if stack is not None:
                stack.push(MoveCommand(self, self._drag_start, self.pos()))
        self._drag_start = None


class MoveCommand(QUndoCommand):
    """Undoable move of one component item."""

    def __init__(self, item: ComponentItem, old_pos: QPointF, new_pos: QPointF) -> None:
        super().__init__(f"Di chuyển {item.component.id}")
        self._item = item
        self._old = QPointF(old_pos)
        self._new = QPointF(new_pos)

    def undo(self) -> None:
        self._item.setPos(self._old)

    def redo(self) -> None:
        self._item.setPos(self._new)


class MoveComponentCommand(QUndoCommand):
    """Undoable move of a component to exact coordinates (no grid snapping)."""

    def __init__(
        self,
        scene: CanvasScene,
        component: ComponentBase,
        old_xy: tuple[float, float],
        new_xy: tuple[float, float],
    ) -> None:
        super().__init__(f"Di chuyển {component.id}")
        self._scene = scene
        self._component = component
        self._old = old_xy
        self._new = new_xy

    def _apply(self, xy: tuple[float, float]) -> None:
        self._component.x_mm, self._component.y_mm = xy
        self._scene.sync_positions()

    def undo(self) -> None:
        self._apply(self._old)

    def redo(self) -> None:
        self._apply(self._new)


class AddComponentCommand(QUndoCommand):
    """Undoable add of one component."""

    def __init__(self, scene: CanvasScene, component: ComponentBase) -> None:
        super().__init__(f"Thêm {component.id}")
        self._scene = scene
        self._component = component

    def undo(self) -> None:
        self._scene.remove_component(self._component)

    def redo(self) -> None:
        self._scene.add_component(self._component)


class SetPropertyCommand(QUndoCommand):
    """Undoable change of one component field."""

    def __init__(
        self,
        component: ComponentBase,
        field: str,
        old: Any,
        new: Any,
        callback: Any,
    ) -> None:
        super().__init__(f"Sửa {field} của {component.id}")
        self._component = component
        self._field = field
        self._old = old
        self._new = new
        self._callback = callback

    def undo(self) -> None:
        setattr(self._component, self._field, self._old)
        self._callback()

    def redo(self) -> None:
        setattr(self._component, self._field, self._new)
        self._callback()
