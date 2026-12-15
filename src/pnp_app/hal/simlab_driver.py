"""Motion driver that controls the SimLab world directly (no TCP, no G-code).

The unified app embeds the SimLab bench, so the machine page can drive the
simulated world in-process: every :class:`MotionDriver` call maps onto a
:class:`World` method. The world is advanced by the SimLab run panel timer, so
``wait_motion_done`` only has to poll until the move finishes.

World errors are translated into the app's error codes so the controller and
the UI show the same messages as with a real machine.
"""
from __future__ import annotations

import time

from pnp_simlab.engine.world import (
    EstopError,
    HomeSwitchError,
    SoftLimitError,
    World,
)
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.core.errors import ErrorCode, PnpError

POLL_S = 0.01
HOME_TIMEOUT_S = 30.0


class SimLabMotionDriver:
    """A :class:`MotionDriver` bound to a live SimLab :class:`SimContext`."""

    def __init__(self, context: SimContext) -> None:
        self._context = context
        self._connected = False

    @property
    def world(self) -> World:
        """The running world; built on first use."""
        return self._context.world

    def connect(self) -> str:
        """Open the connection and return firmware information."""
        self._connected = True
        return "SimLab direct"

    def disconnect(self) -> None:
        """Close the connection."""
        self._connected = False

    def is_connected(self) -> bool:
        """Return True when the driver is connected."""
        return self._connected

    def home(self) -> None:
        """Run the homing sequence and wait until every axis is home."""
        try:
            self.world.home()
        except HomeSwitchError as exc:
            raise PnpError(ErrorCode.HOMING_FAILED, str(exc)) from exc
        except EstopError as exc:
            raise PnpError(ErrorCode.INVALID_STATE, "estop") from exc
        self.wait_motion_done(HOME_TIMEOUT_S)

    def move(self, targets: dict[str, float], feedrate_mm_s: float) -> None:
        """Start a move; returns immediately without waiting for completion."""
        try:
            self.world.start_move(dict(targets), feedrate_mm_s)
        except SoftLimitError as exc:
            raise PnpError(ErrorCode.SOFT_LIMIT, f"{exc.axis} out of range") from exc
        except EstopError as exc:
            raise PnpError(ErrorCode.INVALID_STATE, "estop") from exc
        except KeyError as exc:
            raise PnpError(ErrorCode.INTERNAL, f"unknown axis {exc}") from exc
        except RuntimeError as exc:
            raise PnpError(ErrorCode.INVALID_STATE, str(exc)) from exc

    def wait_motion_done(self, timeout_s: float) -> None:
        """Block until the current move finishes or raise E103 on timeout."""
        deadline = time.monotonic() + timeout_s
        world = self.world
        while world.moving():
            if time.monotonic() >= deadline:
                raise PnpError(ErrorCode.COMMAND_TIMEOUT, "motion did not finish")
            time.sleep(POLL_S)

    def get_position(self) -> dict[str, float]:
        """Return the current position of every axis in mm."""
        return self.world.get_position()

    def set_actuator(self, name: str, on: bool) -> None:
        """Switch an actuator on or off."""
        try:
            self.world.set_actuator(name, on)
        except KeyError as exc:
            raise PnpError(ErrorCode.INTERNAL, f"unknown actuator {name!r}") from exc

    def read_sensor(self, name: str) -> float:
        """Read a sensor value (kPa for pressure sensors)."""
        try:
            return self.world.read_sensor(name)
        except KeyError as exc:
            raise PnpError(ErrorCode.INTERNAL, f"unknown sensor {name!r}") from exc

    def emergency_stop(self) -> None:
        """Stop all motion immediately."""
        self.world.emergency_stop()
