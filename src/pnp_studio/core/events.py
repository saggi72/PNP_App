"""Thread-safe publish/subscribe event bus."""
from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

Handler = Callable[[dict[str, Any]], None]

# Standard topics used by the application.
TOPIC_MACHINE_STATE = "machine.state"
TOPIC_MACHINE_POSITION = "machine.position"
TOPIC_MACHINE_IO = "machine.io"
TOPIC_MACHINE_ERROR = "machine.error"


class EventBus:
    """Thread-safe event bus; handlers are called outside the internal lock."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._handlers: dict[str, list[Handler]] = {}

    def subscribe(self, topic: str, handler: Handler) -> Callable[[], None]:
        """Register a handler; returns a function that unsubscribes it."""
        with self._lock:
            self._handlers.setdefault(topic, []).append(handler)

        def unsubscribe() -> None:
            with self._lock:
                handlers = self._handlers.get(topic)
                if handlers and handler in handlers:
                    handlers.remove(handler)

        return unsubscribe

    def publish(self, topic: str, payload: dict[str, Any]) -> None:
        """Call every handler of the topic; a failing handler does not stop the others."""
        with self._lock:
            handlers = list(self._handlers.get(topic, []))
        for handler in handlers:
            try:
                handler(payload)
            except Exception:
                # One bad handler must not break the others.
                logger.exception("event handler failed for topic %s", topic)
