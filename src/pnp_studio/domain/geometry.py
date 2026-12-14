"""Immutable 3D location with rotation."""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Location:
    """A point in machine coordinates (mm) with a rotation in degrees."""

    x: float
    y: float
    z: float = 0.0
    rotation: float = 0.0

    def __add__(self, other: Location) -> Location:
        return Location(
            self.x + other.x,
            self.y + other.y,
            self.z + other.z,
            self.rotation + other.rotation,
        )

    def __sub__(self, other: Location) -> Location:
        return Location(
            self.x - other.x,
            self.y - other.y,
            self.z - other.z,
            self.rotation - other.rotation,
        )

    def distance_xy(self, other: Location) -> float:
        """Euclidean distance in the XY plane."""
        return math.hypot(self.x - other.x, self.y - other.y)

    def with_z(self, z: float) -> Location:
        """Copy of this location with a new Z."""
        return Location(self.x, self.y, z, self.rotation)
