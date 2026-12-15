"""Tests of the V02 geometry: extrusion, rails, ball screws and motors."""
from __future__ import annotations

import numpy as np
import pytest

from pnp_simlab.view3d.geometry.ballscrew import (
    THREAD_DEPTH_MM,
    BallscrewParams,
    BearingBlockParams,
    CouplingParams,
    NutParams,
    ballscrew_nut,
    ballscrew_shaft,
    bearing_block,
    coupling,
    threaded_shaft,
)
from pnp_simlab.view3d.geometry.extrusion import ExtrusionParams, extrusion_bar
from pnp_simlab.view3d.geometry.motors import MotorParams, stepper_motor
from pnp_simlab.view3d.geometry.rails import (
    CarriageBlockParams,
    LinearRailParams,
    carriage_block,
    linear_rail,
)

TOL = 0.01


def assert_bounds(mesh: object, expected: tuple[float, float, float, float, float, float]) -> None:
    bounds = np.array(mesh.bounds)  # type: ignore[attr-defined]
    assert np.allclose(bounds, np.array(expected), atol=TOL), (bounds, expected)
    assert mesh.n_points > 0  # type: ignore[attr-defined]
    assert mesh.n_faces > 0  # type: ignore[attr-defined]


def test_extrusion_2020_bounds() -> None:
    mesh = extrusion_bar(ExtrusionParams(width_mm=20.0, length_mm=100.0))
    assert_bounds(mesh, (0.0, 100.0, -10.0, 10.0, -10.0, 10.0))


def test_extrusion_4040_bounds() -> None:
    mesh = extrusion_bar(ExtrusionParams(width_mm=40.0, length_mm=250.0))
    assert_bounds(mesh, (0.0, 250.0, -20.0, 20.0, -20.0, 20.0))


def test_linear_rail_bounds() -> None:
    mesh = linear_rail(LinearRailParams(length_mm=200.0, width_mm=15.0, height_mm=12.0))
    assert_bounds(mesh, (0.0, 200.0, -7.5, 7.5, 0.0, 12.0))


def test_carriage_block_bounds() -> None:
    mesh = carriage_block(CarriageBlockParams(length_mm=40.0, width_mm=24.0, height_mm=14.0))
    assert_bounds(mesh, (0.0, 40.0, -12.0, 12.0, 0.0, 14.0))


def test_ballscrew_shaft_bounds() -> None:
    mesh = ballscrew_shaft(BallscrewParams(length_mm=300.0, diameter_mm=12.0))
    assert_bounds(mesh, (0.0, 300.0, -6.0, 6.0, -6.0, 6.0))


def test_threaded_shaft_adds_thread() -> None:
    params = BallscrewParams(length_mm=300.0, diameter_mm=12.0)
    plain = ballscrew_shaft(params)
    threaded = threaded_shaft(params)
    assert threaded.n_points > plain.n_points
    half = THREAD_DEPTH_MM / 2.0
    bounds = np.array(threaded.bounds)
    expected = np.array((-half, 300.0 + half, -6.0 - half, 6.0 + half, -6.0 - half, 6.0 + half))
    # The thread tube is a 6-sided polygon, so its bounds stay just inside the ideal radius.
    assert np.allclose(bounds, expected, atol=0.05), (bounds, expected)


def test_ballscrew_nut_bounds() -> None:
    mesh = ballscrew_nut(NutParams(length_mm=30.0, diameter_mm=24.0))
    assert_bounds(mesh, (0.0, 30.0, -12.0, 12.0, -12.0, 12.0))


def test_bearing_block_bounds() -> None:
    mesh = bearing_block(BearingBlockParams(width_mm=40.0, height_mm=30.0, depth_mm=20.0))
    assert_bounds(mesh, (0.0, 20.0, -20.0, 20.0, 0.0, 30.0))


def test_coupling_bounds() -> None:
    mesh = coupling(CouplingParams(length_mm=25.0, diameter_mm=16.0))
    assert_bounds(mesh, (0.0, 25.0, -8.0, 8.0, -8.0, 8.0))


def test_motor_solid_shaft_bounds() -> None:
    mesh = stepper_motor(MotorParams(frame="NEMA17", shaft="solid"))
    half = 42.3 / 2.0
    assert_bounds(mesh, (-15.0, 40.0, -half, half, -half, half))


def test_motor_hollow_shaft_bounds() -> None:
    mesh = stepper_motor(MotorParams(frame="NEMA11", shaft="hollow", shaft_length_mm=10.0))
    half = 28.2 / 2.0
    assert_bounds(mesh, (-10.0, 32.0, -half, half, -half, half))


def test_motor_hollow_shaft_has_inner_hole() -> None:
    mesh = stepper_motor(MotorParams(frame="NEMA8", shaft="hollow"))
    shaft_points = mesh.points[mesh.points[:, 0] < -1.0]
    radii = np.hypot(shaft_points[:, 1], shaft_points[:, 2])
    assert radii.min() > 0.5  # inner wall exists, the shaft is not solid
    assert radii.max() == pytest.approx(2.0, abs=TOL)
