"""Qt bridge: turns EventBus events into Qt signals on the UI thread."""
from __future__ import annotations

from typing import Any

from PyQt6.QtCore import QObject, pyqtSignal

from pnp_studio.core.events import (
    TOPIC_MACHINE_ERROR,
    TOPIC_MACHINE_IO,
    TOPIC_MACHINE_POSITION,
    TOPIC_MACHINE_STATE,
    EventBus,
)


class QtEventBridge(QObject):
    """Re-emits bus events as Qt signals so widgets update on the UI thread."""

    state_changed = pyqtSignal(str)
    position_changed = pyqtSignal(dict)
    io_changed = pyqtSignal(dict)
    error_raised = pyqtSignal(str, str)

    def __init__(self, bus: EventBus, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._unsubscribers = [
            bus.subscribe(TOPIC_MACHINE_STATE, self._on_state),
            bus.subscribe(TOPIC_MACHINE_POSITION, self._on_position),
            bus.subscribe(TOPIC_MACHINE_IO, self._on_io),
            bus.subscribe(TOPIC_MACHINE_ERROR, self._on_error),
        ]

    def close(self) -> None:
        """Unsubscribe from the bus."""
        for unsubscribe in self._unsubscribers:
            unsubscribe()
        self._unsubscribers.clear()

    def _on_state(self, payload: dict[str, Any]) -> None:
        self.state_changed.emit(str(payload.get("state", "")))

    def _on_position(self, payload: dict[str, Any]) -> None:
        self.position_changed.emit(dict(payload.get("position", {})))

    def _on_io(self, payload: dict[str, Any]) -> None:
        self.io_changed.emit(dict(payload))

    def _on_error(self, payload: dict[str, Any]) -> None:
        self.error_raised.emit(str(payload.get("code", "")), str(payload.get("detail", "")))
