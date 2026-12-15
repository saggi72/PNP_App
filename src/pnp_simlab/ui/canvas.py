"""Top-down canvas: scene with grid and rulers, view with zoom and drop."""
from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, pyqtSignal
from PyQt6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDragMoveEvent,
    QDropEvent,
    QPainter,
    QPen,
    QUndoStack,
)
from PyQt6.QtWidgets import QGraphicsScene, QGraphicsView

from pnp_simlab.model.components import ComponentBase
from pnp_simlab.model.layout import Layout
from pnp_simlab.ui.items import (
    AddComponentCommand,
    ComponentItem,
    MoveComponentCommand,
    create_component,
)

MIME_TYPE = "application/x-pnp-component"
GRID_MM = 10.0
MAJOR_MM = 50.0


class CanvasScene(QGraphicsScene):
    """Scene holding the layout components in millimetre coordinates."""

    component_added = pyqtSignal(object)
    component_removed = pyqtSignal(object)
    layout_changed = pyqtSignal()

    def __init__(self, parent: object = None) -> None:
        super().__init__(parent)
        self.layout = Layout(name="moi")
        self.snap_mm = 1.0
        self.undo_stack = QUndoStack(self)
        self._items: dict[str, ComponentItem] = {}

    def set_layout(self, layout: Layout) -> None:
        """Replace the whole layout and rebuild every item."""
        self.clear()
        self._items.clear()
        self.layout = layout
        self.undo_stack.clear()
        for component in layout.components:
            self.add_component(component)
        self.update_scene_rect()

    def add_component(self, component: ComponentBase) -> ComponentItem:
        """Add one component to the layout and the scene."""
        if all(existing.id != component.id for existing in self.layout.components):
            self.layout.components.append(component)
        item = ComponentItem(component)
        self.addItem(item)
        self._items[component.id] = item
        self.component_added.emit(component)
        self.layout_changed.emit()
        return item

    def remove_component(self, component: ComponentBase) -> None:
        """Remove one component from the layout and the scene."""
        item = self._items.pop(component.id, None)
        if item is not None:
            self.removeItem(item)
        self.layout.components = [
            existing for existing in self.layout.components if existing.id != component.id
        ]
        self.component_removed.emit(component)
        self.layout_changed.emit()

    def drop_component(self, kind: str, x_mm: float, y_mm: float) -> ComponentItem:
        """Create a component at the drop point through the undo stack."""
        existing = {component.id for component in self.layout.components}
        component = create_component(kind, x_mm, y_mm, existing)
        self.undo_stack.push(AddComponentCommand(self, component))
        return self._items[component.id]

    def sync_positions(self) -> None:
        """Move every item to its component's coordinates (exact, no snapping)."""
        snap = self.snap_mm
        self.snap_mm = 0.0
        try:
            for item in self._items.values():
                target = QPointF(item.component.x_mm, item.component.y_mm)
                if item.pos() != target:
                    item.setPos(target)
        finally:
            self.snap_mm = snap
        self.layout_changed.emit()

    def move_component(self, component_id: str, x_mm: float, y_mm: float) -> bool:
        """Move a component to exact coordinates through the undo stack."""
        for component in self.layout.components:
            if component.id == component_id:
                old = (component.x_mm, component.y_mm)
                if old == (x_mm, y_mm):
                    return False
                self.undo_stack.push(MoveComponentCommand(self, component, old, (x_mm, y_mm)))
                return True
        return False

    def item_for(self, component_id: str) -> ComponentItem | None:
        """Return the canvas item of a component id."""
        return self._items.get(component_id)

    def update_scene_rect(self) -> None:
        """Fit the scene rectangle to the work area."""
        area = self.layout.first("work_area")
        if area is not None:
            self.setSceneRect(-20.0, -20.0, area.size_x_mm + 40.0, area.size_y_mm + 40.0)
        else:
            self.setSceneRect(-20.0, -20.0, 540.0, 540.0)

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        painter.fillRect(rect, QColor(35, 35, 35))
        minor = QPen(QColor(55, 55, 55), 0)
        major = QPen(QColor(80, 80, 80), 0)
        left = int(rect.left()) - (int(rect.left()) % int(GRID_MM))
        top = int(rect.top()) - (int(rect.top()) % int(GRID_MM))
        x = left
        while x < rect.right():
            painter.setPen(major if x % MAJOR_MM == 0 else minor)
            painter.drawLine(QPointF(x, rect.top()), QPointF(x, rect.bottom()))
            x += GRID_MM
        y = top
        while y < rect.bottom():
            painter.setPen(major if y % MAJOR_MM == 0 else minor)
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))
            y += GRID_MM

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(QPen(QColor(190, 190, 190), 0))
        x = int(rect.left()) - (int(rect.left()) % int(MAJOR_MM))
        while x < rect.right():
            painter.drawText(QPointF(x + 1.0, rect.top() + 8.0), str(int(x)))
            x += MAJOR_MM
        y = int(rect.top()) - (int(rect.top()) % int(MAJOR_MM))
        while y < rect.bottom():
            painter.drawText(QPointF(rect.left() + 1.0, y - 2.0), str(int(y)))
            y += MAJOR_MM


class CanvasView(QGraphicsView):
    """View with wheel zoom, rubber band selection and palette drops."""

    def __init__(self, scene: CanvasScene, parent: object = None) -> None:
        super().__init__(scene, parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setAcceptDrops(True)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.scale(2.0, 2.0)

    def wheelEvent(self, event: object) -> None:
        delta = event.angleDelta().y()
        factor = 1.15 if delta > 0 else 1.0 / 1.15
        self.scale(factor, factor)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasFormat(MIME_TYPE):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if event.mimeData().hasFormat(MIME_TYPE):
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasFormat(MIME_TYPE):
            kind = bytes(event.mimeData().data(MIME_TYPE)).decode("utf-8")
            point = self.mapToScene(event.position().toPoint())
            scene = self.scene()
            if isinstance(scene, CanvasScene):
                scene.drop_component(kind, point.x(), point.y())
            event.acceptProposedAction()
        else:
            super().dropEvent(event)
