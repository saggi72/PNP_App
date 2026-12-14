"""Motion driver interface."""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class MotionDriver(Protocol):
    """Interface every motion driver must implement."""

    def connect(self) -> str:
        """Open the connection and return firmware information."""
        ...

    def disconnect(self) -> None:
        """Close the connection."""
        ...

    def is_connected(self) -> bool:
        """Return True when the driver is connected."""
        ...

    def home(self) -> None:
        """Run the homing sequence."""
        ...

    def move(self, targets: dict[str, float], feedrate_mm_s: float) -> None:
        """Start a move; returns immediately without waiting for completion."""
        ...

    def wait_motion_done(self, timeout_s: float) -> None:
        """Block until the current move finishes or raise E103 on timeout."""
        ...

    def get_position(self) -> dict[str, float]:
        """Return the current position of every axis in mm."""
        ...

    def set_actuator(self, name: str, on: bool) -> None:
        """Switch an actuator on or off."""
        ...

    def read_sensor(self, name: str) -> float:
        """Read a sensor value (kPa for pressure sensors)."""
        ...

    def emergency_stop(self) -> None:
        """Stop all motion immediately."""
        ...
