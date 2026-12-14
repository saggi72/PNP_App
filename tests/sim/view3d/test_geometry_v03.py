"""Tests of the V03 geometry: head, nozzle, camera and misc parts."""
from __future__ import annotations

import numpy as np

from pnp_simlab.view3d.geometry.camera import CameraParams, camera_module
from pnp_simlab.view3d.geometry.head import (
    HeadPlateParams,
    NozzleHolderParams,
    ZAxisParams,
    head_plate,
    nozzle_holder,
    z_axis_block,
)
from pnp_simlab.view3d.geometry.misc import (
    CoverParams,
    EStopParams,
    NozzleChangerParams,
    PumpParams,
    RejectBoxParams,
    cover_shell,
    estop_button,
    nozzle_changer,
    reject_box,
    vacuum_pump,
)
from pnp_simlab.view3d.geometry.nozzle import NozzleParams, nozzle_tip

TOL = 0.01


def assert_bounds(mesh: object, expected: tuple[float, float, float, float, float, float]) -> None:
    bounds = np.array(mesh.bounds)  # type: ignore[attr-defined]
    assert np.allclose(bounds, np.array(expected), atol=TOL), (bounds, expected)
    assert mesh.n_points > 0  # type: ignore[attr-defined]
    assert mesh.n_faces > 0  # type: ignore[attr-defined]


def test_head_plate_bounds() -> None:
    mesh = head_plate(HeadPlateParams(width_mm=120.0, depth_mm=60.0, thickness_mm=8.0))
    assert_bounds(mesh, (-60.0, 60.0, -30.0, 30.0, 0.0, 8.0))


def test_z_axis_block_bounds() -> None:
    mesh = z_axis_block(ZAxisParams(width_mm=30.0, depth_mm=25.0, travel_mm=30.0))
    assert_bounds(mesh, (-15.0, 15.0, -12.5, 12.5, -30.0, 0.0))


def test_nozzle_holder_bounds() -> None:
    mesh = nozzle_holder(NozzleHolderParams(width_mm=20.0, depth_mm=20.0, height_mm=15.0))
    assert_bounds(mesh, (-10.0, 10.0, -10.0, 10.0, 0.0, 15.0))


def test_nozzle_tip_bounds_and_origin() -> None:
    mesh = nozzle_tip(NozzleParams(tip_type="503", length_mm=20.0))
    body_diameter = max(0.7 * 3.0, 3.0)
    assert_bounds(
        mesh,
        (-body_diameter / 2.0, body_diameter / 2.0, -body_diameter / 2.0, body_diameter / 2.0, -20.0, 0.0),
    )


def test_nozzle_tip_cone_reaches_tip_diameter() -> None:
    mesh = nozzle_tip(NozzleParams(tip_type="505", length_mm=20.0))
    tip_points = mesh.points[mesh.points[:, 2] < -19.0]
    radii = np.hypot(tip_points[:, 0], tip_points[:, 1])
    assert radii.max() <= 1.5 / 2.0 + TOL


def test_camera_module_bounds() -> None:
    mesh = camera_module(CameraParams())
    assert_bounds(mesh, (-15.0, 15.0, -15.0, 15.0, -12.0, 25.0))


def test_camera_without_ring_light() -> None:
    mesh = camera_module(CameraParams(ring_light=False))
    assert_bounds(mesh, (-15.0, 15.0, -15.0, 15.0, -12.0, 25.0))


def test_nozzle_changer_bounds() -> None:
    mesh = nozzle_changer(NozzleChangerParams(width_mm=80.0, depth_mm=40.0, height_mm=30.0))
    assert_bounds(mesh, (-40.0, 40.0, -20.0, 20.0, 0.0, 36.0))


def test_reject_box_bounds() -> None:
    mesh = reject_box(RejectBoxParams(width_mm=60.0, depth_mm=60.0, height_mm=40.0))
    assert_bounds(mesh, (-30.0, 30.0, -30.0, 30.0, 0.0, 40.0))


def test_vacuum_pump_bounds() -> None:
    mesh = vacuum_pump(PumpParams(width_mm=120.0, depth_mm=80.0, height_mm=100.0))
    assert_bounds(mesh, (-60.0, 60.0, -40.0, 40.0, 0.0, 100.0))


def test_cover_shell_bounds() -> None:
    mesh = cover_shell(CoverParams(width_mm=600.0, depth_mm=500.0, height_mm=400.0))
    assert_bounds(mesh, (-300.0, 300.0, -250.0, 250.0, 0.0, 400.0))


def test_estop_button_bounds() -> None:
    mesh = estop_button(EStopParams(diameter_mm=40.0, height_mm=30.0))
    assert_bounds(mesh, (-20.0, 20.0, -20.0, 20.0, 0.0, 30.0))
