"""Machine state machine with latched ERROR and ESTOP states."""
from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum

from pnp_studio.core.errors import ErrorCode, PnpError


class MachineState(StrEnum):
    """States of the pick-and-place machine."""

    DISCONNECTED = "DISCONNECTED"
    CONNECTED = "CONNECTED"
    HOMING = "HOMING"
    IDLE = "IDLE"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    ERROR = "ERROR"
    ESTOP = "ESTOP"


_ALLOWED: dict[MachineState, frozenset[MachineState]] = {
    MachineState.DISCONNECTED: frozenset({MachineState.CONNECTED}),
    MachineState.CONNECTED: frozenset({MachineState.HOMING, MachineState.DISCONNECTED}),
    MachineState.HOMING: frozenset({MachineState.IDLE, MachineState.ERROR}),
    MachineState.IDLE: frozenset(
        {MachineState.HOMING, MachineState.RUNNING, MachineState.DISCONNECTED}
    ),
    MachineState.RUNNING: frozenset({MachineState.PAUSED, MachineState.IDLE}),
    MachineState.PAUSED: frozenset({MachineState.RUNNING, MachineState.IDLE}),
    MachineState.ERROR: frozenset(),
    MachineState.ESTOP: frozenset(),
}

_LATCHED = frozenset({MachineState.ERROR, MachineState.ESTOP})
_HOMED = frozenset({MachineState.IDLE, MachineState.RUNNING, MachineState.PAUSED})

StateChangeCallback = Callable[[MachineState, MachineState], None]


class MachineStateMachine:
    """Tracks the machine state and validates every transition."""

    def __init__(self, on_change: StateChangeCallback | None = None) -> None:
        self._state = MachineState.DISCONNECTED
        self._on_change = on_change

    @property
    def state(self) -> MachineState:
        return self._state

    @property
    def is_homed(self) -> bool:
        """True when the machine has a valid reference position."""
        return self._state in _HOMED

    def transition(self, to: MachineState) -> None:
        """Move to a new state; invalid transitions raise PnpError E204."""
        current = self._state
        if to == current:
            return
        if to not in _ALLOWED[current] and to not in _LATCHED:
            raise PnpError(ErrorCode.INVALID_STATE, f"{current} -> {to}")
        self._state = to
        if self._on_change is not None:
            self._on_change(current, to)

    def reset(self, connected: bool) -> None:
        """Leave a latched ERROR/ESTOP state; target depends on the connection."""
        if self._state not in _LATCHED:
            raise PnpError(ErrorCode.INVALID_STATE, f"reset from {self._state}")
        current = self._state
        self._state = MachineState.CONNECTED if connected else MachineState.DISCONNECTED
        if self._on_change is not None:
            self._on_change(current, self._state)
