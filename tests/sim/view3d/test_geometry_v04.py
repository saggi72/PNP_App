"""Tests of the V04 geometry: feeders, tray, PCB and packages."""
from __future__ import annotations

import numpy as np
import pytest

from pnp_simlab.view3d.geometry.feeder import (
    TAPE_PITCHES_MM,
    ReelParams,
    StripFeederParams,
    TapeFeederParams,
    feeder_label,
    pocket_centers,
    reel,
    strip_feeder,
    tape_feeder,
)
from pnp_simlab.view3d.geometry.packages import PackageParams, package_body
from pnp_simlab.view3d.geometry.pcb import PcbParams, pcb_board
from pnp_simlab.view3d.geometry.tray import TrayParams, ic_tray
from pnp_simlab.view3d.geometry.tray import pocket_centers as tray_centers

TOL = 0.01


def assert_bounds(mesh: object, expected: tuple[float, float, float, float, float, float]) -> None:
    bounds = np.array(mesh.bounds)  # type: ignore[attr-defined]
    assert np.allclose(bounds, np.array(expected), atol=TOL), (bounds, expected)
    assert mesh.n_points > 0  # type: ignore[attr-defined]
    assert mesh.n_faces > 0  # type: ignore[attr-defined]


def test_0201_bounding_box() -> None:
    mesh = package_body(PackageParams(kind="0201"))
    assert_bounds(mesh, (-0.3, 0.3, -0.15, 0.15, 0.0, 0.3))


def test_0201_has_two_terminals() -> None:
    mesh = package_body(PackageParams(kind="0201"))
    left = mesh.points[mesh.points[:, 0] < -0.15]
    right = mesh.points[mesh.points[:, 0] > 0.15]
    assert len(left) > 0 and len(right) > 0


def test_chip_packages_bounding_boxes() -> None:
    for kind, (width, depth, height) in {
        "0402": (1.0, 0.5, 0.5),
        "0603": (1.6, 0.8, 0.8),
        "0805": (2.0, 1.25, 1.0),
        "1206": (3.2, 1.6, 1.1),
    }.items():
        mesh = package_body(PackageParams(kind=kind))  # type: ignore[arg-type]
        assert_bounds(mesh, (-width / 2.0, width / 2.0, -depth / 2.0, depth / 2.0, 0.0, height))


def test_ic_package_bounding_box() -> None:
    mesh = package_body(PackageParams(kind="QFP"))
    assert_bounds(mesh, (-5.0, 5.0, -5.0, 5.0, 0.0, 1.4))


@pytest.mark.parametrize("pitch", TAPE_PITCHES_MM)
def test_tape_pocket_pitch(pitch: float) -> None:
    params = TapeFeederParams(pitch_mm=pitch, length_mm=120.0, pocket_count=20)
    centers = pocket_centers(params)
    assert len(centers) >= 2
    steps = np.diff(centers)
    assert np.allclose(steps, pitch, atol=TOL)


def test_tape_feeder_bounds() -> None:
    mesh = tape_feeder(TapeFeederParams(width_mm=8.0, length_mm=120.0, height_mm=40.0))
    assert_bounds(mesh, (0.0, 120.0, -4.0, 4.0, 0.0, 40.0))


def test_reel_bounds_and_hub_hole() -> None:
    mesh = reel(ReelParams(diameter_mm=177.8, width_mm=8.0, hub_diameter_mm=60.0))
    assert_bounds(mesh, (-88.9, 88.9, -4.0, 4.0, -88.9, 88.9))
    radii = np.hypot(mesh.points[:, 0], mesh.points[:, 2])
    assert radii.min() == pytest.approx(30.0, abs=TOL)


def test_strip_feeder_bounds() -> None:
    mesh = strip_feeder(StripFeederParams(width_mm=30.0, length_mm=150.0, height_mm=20.0))
    assert_bounds(mesh, (0.0, 150.0, -15.0, 15.0, 0.0, 20.0))


def test_feeder_label_has_geometry() -> None:
    label = feeder_label("f1")
    assert label.n_points > 0
    assert label.n_faces > 0
    assert label.bounds[5] - label.bounds[4] > 0.0


def test_tray_bounds_and_pocket_grid() -> None:
    params = TrayParams(width_mm=150.0, depth_mm=100.0, height_mm=12.0, rows=4, cols=6)
    mesh = ic_tray(params)
    assert_bounds(mesh, (-75.0, 75.0, -50.0, 50.0, 0.0, 12.0))
    centers = tray_centers(params)
    assert len(centers) == 24
    xs = sorted({round(x, 6) for x, _ in centers})
    assert len(xs) == 6


def test_pcb_bounds() -> None:
    mesh = pcb_board(PcbParams(width_mm=100.0, depth_mm=80.0, thickness_mm=1.6))
    assert_bounds(mesh, (-50.0, 50.0, -40.0, 40.0, 0.0, 1.6))


def test_pcb_fiducial_position() -> None:
    mesh = pcb_board(
        PcbParams(
            width_mm=100.0,
            depth_mm=80.0,
            thickness_mm=1.6,
            fiducials=((30.0, -20.0), (-30.0, 20.0)),
        )
    )
    top = mesh.points[mesh.points[:, 2] > 1.6]
    near = top[np.hypot(top[:, 0] - 30.0, top[:, 1] + 20.0) < 0.6]
    assert len(near) > 0
    far = top[np.hypot(top[:, 0] + 30.0, top[:, 1] - 20.0) < 0.6]
    assert len(far) > 0
