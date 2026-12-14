"""Simulation clock: real time scaled by a speed factor, with pause and step."""
from __future__ import annotations

import time

MIN_SPEED = 0.1
MAX_SPEED = 50.0


class SimClock:
    """Simulation clock with a speed factor, pause and single step support.

    In real-time mode ``advance`` converts wall-clock time into simulation
    time. In headless mode callers drive the clock with ``advance_by`` so the
    simulation runs as fast as possible.
    """

    def __init__(self, speed: float = 1.0) -> None:
        self._speed = _clamp_speed(speed)
        self._sim_time = 0.0
        self._paused = False
        self._last_real = time.perf_counter()

    @property
    def speed(self) -> float:
        return self._speed

    @property
    def sim_time(self) -> float:
        return self._sim_time

    @property
    def paused(self) -> bool:
        return self._paused

    def set_speed(self, speed: float) -> None:
        """Change the speed factor; the elapsed time is booked at the old speed."""
        self.advance()
        self._speed = _clamp_speed(speed)

    def advance(self) -> float:
        """Advance to the current real time and return the simulation time."""
        now = time.perf_counter()
        if not self._paused:
            self._sim_time += (now - self._last_real) * self._speed
        self._last_real = now
        return self._sim_time

    def advance_by(self, dt_s: float) -> float:
        """Advance the clock by a fixed amount (headless runs and single steps)."""
        if dt_s < 0.0:
            raise ValueError("dt_s must not be negative")
        self._sim_time += dt_s
        return self._sim_time

    def pause(self) -> None:
        """Freeze simulation time."""
        self.advance()
        self._paused = True

    def resume(self) -> None:
        """Continue running in real time."""
        self._last_real = time.perf_counter()
        self._paused = False

    def step(self, dt_s: float) -> float:
        """Advance one fixed step; works while paused."""
        return self.advance_by(dt_s)

    def reset(self) -> None:
        """Return to simulation time zero."""
        self._sim_time = 0.0
        self._last_real = time.perf_counter()


def _clamp_speed(speed: float) -> float:
    return min(max(speed, MIN_SPEED), MAX_SPEED)
