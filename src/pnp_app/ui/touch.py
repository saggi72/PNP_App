"""Touch-screen sizing: big enough buttons and inputs on the operator pages."""
from __future__ import annotations

from PyQt6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QBoxLayout,
    QComboBox,
    QGridLayout,
    QLineEdit,
    QWidget,
)

TOUCH_MIN_PX = 48
TOUCH_SPACING_PX = 12

_TOUCH_TYPES: tuple[type[QWidget], ...] = (QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox)


def make_touch_friendly(root: QWidget) -> None:
    """Give every button and input under ``root`` a 48 px minimum height and roomy spacing.

    Widgets embedded in item views (cell widgets) are left alone so tables keep
    their row height.
    """
    for kind in _TOUCH_TYPES:
        for widget in root.findChildren(kind):
            if _inside_item_view(widget, root):
                continue
            widget.setMinimumHeight(max(widget.minimumHeight(), TOUCH_MIN_PX))
    for layout in root.findChildren(QBoxLayout):
        layout.setSpacing(max(layout.spacing(), TOUCH_SPACING_PX))
    for grid in root.findChildren(QGridLayout):
        grid.setHorizontalSpacing(max(grid.horizontalSpacing(), TOUCH_SPACING_PX))
        grid.setVerticalSpacing(max(grid.verticalSpacing(), TOUCH_SPACING_PX // 2))


def _inside_item_view(widget: QWidget, root: QWidget) -> bool:
    parent = widget.parentWidget()
    while parent is not None and parent is not root:
        if isinstance(parent, QAbstractItemView):
            return True
        parent = parent.parentWidget()
    return False


def is_touch_friendly(widget: QWidget) -> bool:
    """True when the widget's minimum height reaches the touch target size."""
    return widget.minimumHeight() >= TOUCH_MIN_PX
