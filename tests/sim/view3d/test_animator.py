"""Tests of the V07 animator: matrices, interpolation, merged placements."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from pnp_simlab.engine.world import PartPose, PlacementResult
from pnp_simlab.model.layout import Layout
from pnp_simlab.view3d.animator import Animator, Snapshot, package_kind_for
from pnp_simlab.view3d.builder import BEAM_Z_MM, GANTRY_Z_MM, HEAD_Z_MM, build_scene

LAYOUT_PATH = Path(__file__).resolve().parents[3] / "simlab_layouts" / "co_ban_2_nozzle.yaml"


@pytest.fixture()
def graph() -> object:
    return build_scene(Layout.load(LAYOUT_PATH))


def _placement(ref: str, x: float, y: float) -> PlacementResult:
    return PlacementResult(
        ref=ref,
        part_code="R0603",
        target_x_mm=x,
        target_y_mm=y,
        actual_x_mm=x + 0.02,
        actual_y_mm=y - 0.01,
        error_mm=0.022,
        standing=False,
        sim_time=1.0,
    )


def test_head_matrix_follows_axes(graph: object) -> None:
    animator = Animator(graph)  # type: ignore[arg-type]
    animator.update(Snapshot(axes={"X": 100.0, "Y": 50.0}), dt=1.0)
    head = graph.world_matrix("head")  # type: ignore[attr-defined]
    assert np.allclose(head[:3, 3], [100.0, 50.0, HEAD_Z_MM], atol=0.01)
    gantry = graph.world_matrix("gantry_y")  # type: ignore[attr-defined]
    assert np.allclose(gantry[:3, 3], [0.0, 50.0, GANTRY_Z_MM], atol=0.01)
    beam = graph.world_matrix("beam_x")  # type: ignore[attr-defined]
    assert np.allclose(beam[:3, 3], [100.0, 50.0, BEAM_Z_MM], atol=0.01)


def test_nozzle_z_and_rotation(graph: object) -> None:
    animator = Animator(graph)  # type: ignore[arg-type]
    animator.update(Snapshot(axes={"Z1": -5.0, "A": 45.0}), dt=1.0)
    tip = graph.world_matrix("nozzle_tip_1")  # type: ignore[attr-defined]
    assert tip[2, 3] < HEAD_Z_MM - 5.0
    rotate = graph.world_matrix("rotate_a")  # type: ignore[attr-defined]
    angle = np.degrees(np.arctan2(rotate[1, 0], rotate[0, 0]))
    assert angle == pytest.approx(45.0, abs=0.01)


def test_component_on_nozzle_matrix(graph: object) -> None:
    animator = Animator(graph)  # type: ignore[arg-type]
    part = PartPose(part_code="R0603", x_mm=0.1, y_mm=-0.2, rotation_deg=30.0)
    animator.update(Snapshot(axes={}, nozzle_parts={0: part}), dt=1.0)
    component = graph.world_matrix("component_1")  # type: ignore[attr-defined]
    assert graph.node("component_1").visible  # type: ignore[attr-defined]
    assert np.allclose(component[:3, 3][:2], [0.1, -0.2], atol=0.01)


def test_empty_nozzle_hides_component(graph: object) -> None:
    animator = Animator(graph)  # type: ignore[arg-type]
    animator.update(Snapshot(axes={}, nozzle_parts={0: None}), dt=1.0)
    assert not graph.node("component_1").visible  # type: ignore[attr-defined]


def test_interpolation_moves_gradually(graph: object) -> None:
    animator = Animator(graph)  # type: ignore[arg-type]
    animator.update(Snapshot(axes={"X": 100.0}), dt=1.0)
    animator.update(Snapshot(axes={"X": 200.0}), dt=0.05)
    head = graph.world_matrix("head")  # type: ignore[attr-defined]
    assert 100.0 < head[0, 3] < 200.0
    animator.update(Snapshot(axes={"X": 200.0}), dt=1.0)
    head = graph.world_matrix("head")  # type: ignore[attr-defined]
    assert head[0, 3] == pytest.approx(200.0, abs=0.01)


def test_placements_merged_and_not_rebuilt(graph: object) -> None:
    animator = Animator(graph)  # type: ignore[arg-type]
    placements = [_placement("R1", 10.0, 20.0), _placement("R2", 30.0, 20.0), _placement("R3", 50.0, 20.0)]
    animator.update(Snapshot(axes={}, placements=placements), dt=1.0)
    node = graph.node("placed_parts")  # type: ignore[attr-defined]
    assert len(node.meshes) == 1
    mesh = node.meshes[0][0]
    assert mesh.n_points > 0
    first_id = id(mesh)
    animator.update(Snapshot(axes={"X": 5.0}, placements=placements), dt=1.0)
    assert id(graph.node("placed_parts").meshes[0][0]) == first_id  # type: ignore[attr-defined]
    animator.update(Snapshot(axes={}, placements=placements + [_placement("R4", 70.0, 20.0)]), dt=1.0)
    assert len(graph.node("placed_parts").meshes) == 1  # type: ignore[attr-defined]


def test_package_kind_mapping() -> None:
    assert package_kind_for("R0603") == "0603"
    assert package_kind_for("C0402") == "0402"
    assert package_kind_for("IC_SOIC8") == "0603"
