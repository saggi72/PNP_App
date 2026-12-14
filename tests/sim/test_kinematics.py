"""Tests for the simulation clock and trapezoidal kinematics."""
from __future__ import annotations

import math

import pytest

from pnp_simlab.engine.clock import MAX_SPEED, MIN_SPEED, SimClock
from pnp_simlab.engine.kinematics import MultiAxisMove, TrapezoidProfile


def test_trapezoid_duration() -> None:
    profile = TrapezoidProfile(100.0, 100.0, 1000.0)
    assert profile.duration == pytest.approx(1.1)


def test_triangle_duration() -> None:
    profile = TrapezoidProfile(1.0, 100.0, 1000.0)
    assert profile.duration == pytest.approx(2.0 * math.sqrt(1.0 / 1000.0))


def test_travelled_endpoints_and_midpoint() -> None:
    profile = TrapezoidProfile(100.0, 100.0, 1000.0)
    assert profile.travelled(0.0) == pytest.approx(0.0)
    assert profile.travelled(profile.duration) == pytest.approx(100.0)
    assert profile.travelled(profile.duration + 5.0) == pytest.approx(100.0)
    assert profile.travelled(0.55) == pytest.approx(50.0)


def test_speed_profile() -> None:
    profile = TrapezoidProfile(100.0, 100.0, 1000.0)
    assert profile.speed_at(0.0) == pytest.approx(0.0)
    assert profile.speed_at(0.05) == pytest.approx(50.0)
    assert profile.speed_at(0.55) == pytest.approx(100.0)
    assert profile.speed_at(profile.duration) == pytest.approx(0.0)


def test_zero_distance_profile() -> None:
    profile = TrapezoidProfile(0.0, 100.0, 1000.0)
    assert profile.duration == 0.0
    assert profile.travelled(1.0) == 0.0


def test_invalid_limits_raise() -> None:
    with pytest.raises(ValueError):
        TrapezoidProfile(10.0, 0.0, 1000.0)
    with pytest.raises(ValueError):
        TrapezoidProfile(10.0, 100.0, 0.0)


def test_multi_axis_move_waits_for_slowest_axis() -> None:
    move = MultiAxisMove(
        moves={"X": (0.0, 100.0), "Y": (0.0, 10.0)},
        limits={"X": (100.0, 1000.0), "Y": (100.0, 1000.0)},
    )
    assert move.duration == pytest.approx(1.1)
    assert move.position_at(0.0) == {"X": pytest.approx(0.0), "Y": pytest.approx(0.0)}
    mid = move.position_at(0.55)
    assert mid["X"] == pytest.approx(50.0)
    assert mid["Y"] == pytest.approx(10.0)
    end = move.position_at(move.duration)
    assert end["X"] == pytest.approx(100.0)
    assert end["Y"] == pytest.approx(10.0)
    assert move.done_at(move.duration)
    assert not move.done_at(move.duration - 0.01)


def test_multi_axis_move_negative_direction() -> None:
    move = MultiAxisMove(
        moves={"Z1": (0.0, -30.0)},
        limits={"Z1": (50.0, 500.0)},
    )
    assert move.position_at(move.duration)["Z1"] == pytest.approx(-30.0)
    assert move.position_at(0.0)["Z1"] == pytest.approx(0.0)


def test_multi_axis_move_unknown_axis_raises() -> None:
    with pytest.raises(ValueError):
        MultiAxisMove(moves={"Q": (0.0, 1.0)}, limits={"X": (10.0, 10.0)})


def test_clock_speed_is_clamped() -> None:
    clock = SimClock(speed=0.01)
    assert clock.speed == pytest.approx(MIN_SPEED)
    clock.set_speed(1000.0)
    assert clock.speed == pytest.approx(MAX_SPEED)


def test_clock_pause_and_step() -> None:
    clock = SimClock(speed=1.0)
    clock.pause()
    frozen = clock.sim_time
    clock.advance()
    assert clock.sim_time == pytest.approx(frozen)
    clock.step(0.25)
    assert clock.sim_time == pytest.approx(frozen + 0.25)
    clock.resume()
    assert not clock.paused


def test_clock_advance_by_rejects_negative() -> None:
    clock = SimClock()
    with pytest.raises(ValueError):
        clock.advance_by(-1.0)


def test_clock_reset() -> None:
    clock = SimClock()
    clock.advance_by(5.0)
    clock.reset()
    assert clock.sim_time == pytest.approx(0.0)
