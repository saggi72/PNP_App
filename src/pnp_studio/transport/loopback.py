"""In-memory transport for tests and the simulator."""
from __future__ import annotations

import queue
from collections.abc import Callable

from pnp_studio.core.errors import ErrorCode, PnpError


class LoopbackTransport:
    """Transport that answers every line with a canned responder."""

    def __init__(self, responder: Callable[[str], list[str]]) -> None:
        self._responder = responder
        self._queue: queue.Queue[str] = queue.Queue()
        self._open = False
        self._disconnected = False
        self.sent: list[str] = []

    def open(self) -> None:
        self._open = True
        self._disconnected = False

    def close(self) -> None:
        self._open = False

    def is_open(self) -> bool:
        return self._open

    def disconnect(self) -> None:
        """Simulate a lost connection."""
        self._disconnected = True

    def write_line(self, line: str) -> None:
        self._require_link()
        self.sent.append(line)
        for response in self._responder(line):
            self._queue.put(response)

    def read_line(self, timeout_s: float) -> str | None:
        self._require_link()
        try:
            return self._queue.get(timeout=timeout_s)
        except queue.Empty:
            return None

    def _require_link(self) -> None:
        if self._disconnected or not self._open:
            raise PnpError(ErrorCode.CONNECTION_LOST, "loopback link is down")
