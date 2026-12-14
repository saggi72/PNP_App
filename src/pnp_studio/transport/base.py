"""Transport interface for line based serial links."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class Transport(Protocol):
    """Line based transport used by the G-code driver."""

    def open(self) -> None:
        """Open the underlying connection."""
        ...

    def close(self) -> None:
        """Close the underlying connection."""
        ...

    def is_open(self) -> bool:
        """Return True when the connection is open."""
        ...

    def write_line(self, line: str) -> None:
        """Send one line (without the trailing newline)."""
        ...

    def read_line(self, timeout_s: float) -> str | None:
        """Read one line; None on timeout, PnpError E102 when the link is lost."""
        ...
