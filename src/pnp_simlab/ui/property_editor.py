"""Property editor for the selected component with undoable edits."""
from __future__ import annotations

from typing import Any, Literal, get_args, get_origin

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QWidget,
)

from pnp_simlab.model.components import ComponentBase
from pnp_simlab.ui.items import KIND_LABELS, SetPropertyCommand


class PropertyEditor(QWidget):
    """Form of the selected component's fields; every edit is undoable."""

    changed = pyqtSignal()

    def __init__(self, parent: object = None) -> None:
        super().__init__(parent)
        self._form = QFormLayout(self)
        self._component: ComponentBase | None = None
        self._undo_stack: Any = None
        self._editors: dict[str, tuple[Any, str]] = {}
        self._rebuild()

    def set_undo_stack(self, stack: Any) -> None:
        """Attach the undo stack used for property edits."""
        self._undo_stack = stack

    def set_component(self, component: ComponentBase | None) -> None:
        """Show the fields of the given component."""
        self._component = component
        self._rebuild()

    def refresh_values(self) -> None:
        """Reload editor values from the model without emitting signals."""
        if self._component is None:
            return
        for name, (editor, editor_type) in self._editors.items():
            value = getattr(self._component, name)
            editor.blockSignals(True)
            if editor_type == "bool":
                editor.setChecked(bool(value))
            elif editor_type == "int":
                editor.setValue(int(value))
            elif editor_type == "float":
                editor.setValue(float(value))
            elif editor_type == "str":
                editor.setText(str(value))
            elif editor_type == "list":
                editor.setText(", ".join(str(item) for item in value))
            elif editor_type == "literal":
                editor.setCurrentText(str(value))
            editor.blockSignals(False)

    def _rebuild(self) -> None:
        while self._form.rowCount():
            self._form.removeRow(0)
        self._editors.clear()
        if self._component is None:
            self._form.addRow(QLabel("Chọn một linh kiện để sửa thuộc tính"))
            return
        label = KIND_LABELS.get(self._component.kind, self._component.kind)
        self._form.addRow(QLabel(f"{label} — {self._component.id}"))
        for name, field in type(self._component).model_fields.items():
            if name == "kind":
                continue
            value = getattr(self._component, name)
            editor = self._make_editor(name, field.annotation, value)
            if editor is not None:
                self._form.addRow(name, editor)

    def _make_editor(self, name: str, annotation: Any, value: Any) -> QWidget | None:
        origin = get_origin(annotation)
        if origin is Literal:
            editor = QComboBox()
            for option in get_args(annotation):
                editor.addItem(str(option), option)
            editor.setCurrentText(str(value))
            editor.currentIndexChanged.connect(
                lambda index, n=name, e=editor: self._apply(n, e.currentData())
            )
            self._editors[name] = (editor, "literal")
            return editor
        if isinstance(value, bool):
            editor = QCheckBox()
            editor.setChecked(value)
            editor.toggled.connect(lambda checked, n=name: self._apply(n, checked))
            self._editors[name] = (editor, "bool")
            return editor
        if isinstance(value, int):
            editor = QSpinBox()
            editor.setRange(-1000000, 1000000)
            editor.setValue(value)
            editor.valueChanged.connect(lambda v, n=name: self._apply(n, v))
            self._editors[name] = (editor, "int")
            return editor
        if isinstance(value, float):
            editor = QDoubleSpinBox()
            editor.setDecimals(3)
            editor.setRange(-1000000.0, 1000000.0)
            editor.setValue(value)
            editor.valueChanged.connect(lambda v, n=name: self._apply(n, v))
            self._editors[name] = (editor, "float")
            return editor
        if isinstance(value, str):
            editor = QLineEdit(value)
            editor.editingFinished.connect(lambda n=name, e=editor: self._apply(n, e.text()))
            self._editors[name] = (editor, "str")
            return editor
        if isinstance(value, list):
            editor = QLineEdit(", ".join(str(item) for item in value))
            editor.editingFinished.connect(
                lambda n=name, e=editor: self._apply_list(n, e.text())
            )
            self._editors[name] = (editor, "list")
            return editor
        return None

    def _apply(self, name: str, value: Any) -> None:
        if self._component is None:
            return
        old = getattr(self._component, name)
        if old == value:
            return
        if self._undo_stack is not None:
            self._undo_stack.push(
                SetPropertyCommand(self._component, name, old, value, self.changed.emit)
            )
        else:
            setattr(self._component, name, value)
            self.changed.emit()

    def _apply_list(self, name: str, text: str) -> None:
        try:
            values = [float(part) for part in text.split(",") if part.strip()]
        except ValueError:
            return
        self._apply(name, values)
