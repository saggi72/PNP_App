"""Trapezoidal motion profiles for one or more axes."""
from __future__ import annotations

import math


class TrapezoidProfile:
    """Trapezoidal (or triangular) velocity profile for a single axis move."""

    def __init__(self, distance: float, max_speed: float, max_accel: float) -> None:
        if max_speed <= 0.0:
            raise ValueError("max_speed must be positive")
        if max_accel <= 0.0:
            raise ValueError("max_accel must be positive")
        self.distance = abs(distance)
        self.max_speed = max_speed
        self.max_accel = max_accel
        if self.distance == 0.0:
            self._accel_time = 0.0
            self._cruise_time = 0.0
            self._peak_speed = 0.0
            self.duration = 0.0
        elif self.distance >= max_speed * max_speed / max_accel:
            self._accel_time = max_speed / max_accel
            self._cruise_time = (self.distance - max_speed * max_speed / max_accel) / max_speed
            self._peak_speed = max_speed
            self.duration = 2.0 * self._accel_time + self._cruise_time
        else:
            self._peak_speed = math.sqrt(self.distance * max_accel)
            self._accel_time = self._peak_speed / max_accel
            self._cruise_time = 0.0
            self.duration = 2.0 * self._accel_time

    def travelled(self, t: float) -> float:
        """Distance travelled at time t, clamped to [0, distance]."""
        if t <= 0.0 or self.duration == 0.0:
            return 0.0
        if t >= self.duration:
            return self.distance
        if t <= self._accel_time:
            return 0.5 * self.max_accel * t * t
        if t <= self._accel_time + self._cruise_time:
            accel_distance = 0.5 * self.max_accel * self._accel_time * self._accel_time
            return accel_distance + self._peak_speed * (t - self._accel_time)
        remaining = self.duration - t
        return self.distance - 0.5 * self.max_accel * remaining * remaining

    def speed_at(self, t: float) -> float:
        """Speed at time t."""
        if t <= 0.0 or t >= self.duration:
            return 0.0
        if t <= self._accel_time:
            return self.max_accel * t
        if t <= self._accel_time + self._cruise_time:
            return self._peak_speed
        return self.max_accel * (self.duration - t)


class MultiAxisMove:
    """Several axes moving at once; finished when the slowest axis is done."""

    def __init__(
        self,
        moves: dict[str, tuple[float, float]],
        limits: dict[str, tuple[float, float]],
    ) -> None:
        self._starts: dict[str, float] = {}
        self._targets: dict[str, float] = {}
        self._profiles: dict[str, TrapezoidProfile] = {}
        for axis, (start, target) in moves.items():
            if axis not in limits:
                raise ValueError(f"no speed/accel limit for axis {axis!r}")
            max_speed, max_accel = limits[axis]
            self._starts[axis] = start
            self._targets[axis] = target
            self._profiles[axis] = TrapezoidProfile(target - start, max_speed, max_accel)
        self.duration = max(
            (profile.duration for profile in self._profiles.values()), default=0.0
        )

    def position_at(self, t: float) -> dict[str, float]:
        """Position of every axis at time t."""
        result: dict[str, float] = {}
        for axis, profile in self._profiles.items():
            start = self._starts[axis]
            target = self._targets[axis]
            direction = 1.0 if target >= start else -1.0
            result[axis] = start + direction * profile.travelled(t)
        return result

    def done_at(self, t: float) -> bool:
        """True when every axis has reached its target."""
        return t >= self.duration
