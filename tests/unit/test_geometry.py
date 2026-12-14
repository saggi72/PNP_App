"""Tests for the Location geometry type."""
from __future__ import annotations

import dataclasses

import pytest

from pnp_studio.domain.geometry import Location


def test_add() -> None:
    result = Location(1.0, 2.0, 3.0, 10.0) + Location(0.5, -1.0, 2.0, 5.0)
    assert result == Location(1.5, 1.0, 5.0, 15.0)


def test_sub() -> None:
    result = Location(1.0, 2.0, 3.0, 10.0) - Location(0.5, -1.0, 2.0, 5.0)
    assert result == Location(0.5, 3.0, 1.0, 5.0)


def test_distance_xy() -> None:
    assert Location(0.0, 0.0).distance_xy(Location(3.0, 4.0)) == pytest.approx(5.0)
    assert Location(1.0, 1.0).distance_xy(Location(1.0, 1.0)) == pytest.approx(0.0)


def test_with_z_keeps_other_fields() -> None:
    loc = Location(1.0, 2.0, 3.0, 45.0)
    assert loc.with_z(-2.0) == Location(1.0, 2.0, -2.0, 45.0)
    assert loc.z == 3.0


def test_location_is_frozen() -> None:
    loc = Location(1.0, 2.0)
    with pytest.raises(dataclasses.FrozenInstanceError):
        loc.x = 5.0  # type: ignore[misc]
