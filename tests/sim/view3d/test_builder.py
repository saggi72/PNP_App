"""Tests of the V05 builder: sample layout to scene graph."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from pnp_simlab.model.layout import Layout
from pnp_simlab.view3d.builder import build_scene
from pnp_simlab.view3d.scene import kinematic_chain

LAYOUT_PATH = Path(__file__).resolve().parents[3] / "simlab_layouts" / "co_ban_2_nozzle.yaml"


@pytest.fixture(scope="module")
def layout() -> Layout:
    return Layout.load(LAYOUT_PATH)


@pytest.fixture(scope="module")
def graph(layout: Layout) -> object:
    return build_scene(layout)


def test_every_component_has_a_node(graph: object, layout: Layout) -> None:
    for component in layout.components:
        if component.kind in ("work_area", "gantry", "head", "nozzle_tip"):
            continue
        assert component.id in graph, component.id  # type: ignore[operator]


def test_component_positions_match_layout(graph: object, layout: Layout) -> None:
    for component in layout.components:
        if component.kind in ("work_area", "gantry", "head", "nozzle_tip", "camera_top"):
            continue
        world = graph.world_matrix(component.id)  # type: ignore[attr-defined]
        assert np.allclose(world[:3, 3], [component.x_mm, component.y_mm, 0.0], atol=0.01), (
            component.id,
            world[:3, 3],
        )


def test_work_area_position(graph: object, layout: Layout) -> None:
    area = layout.first("work_area")
    assert area is not None
    world = graph.world_matrix(area.id)  # type: ignore[attr-defined]
    assert np.allclose(world[:3, 3], [area.origin_x_mm, area.origin_y_mm, 0.0], atol=0.01)


def test_kinematic_chain_order(graph: object) -> None:
    names = kinematic_chain(2)
    trunk = ["base", "gantry_y", "beam_x", "carriage_x", "head"]
    for child, parent in zip(trunk[1:], trunk[:-1], strict=True):
        assert graph.node(child).parent == parent  # type: ignore[attr-defined]
    for index in range(2):
        branch = names[5 + index * 4 : 9 + index * 4]
        assert graph.node(branch[0]).parent == "head"  # type: ignore[attr-defined]
        for child, parent in zip(branch[1:], branch[:-1], strict=True):
            assert graph.node(child).parent == parent  # type: ignore[attr-defined]


def test_camera_top_is_child_of_head(graph: object) -> None:
    assert graph.node("cam_top").parent == "head"  # type: ignore[attr-defined]


def test_nozzle_tips_attached_to_chain(graph: object) -> None:
    assert len(graph.node("nozzle_tip_1").meshes) > 0  # type: ignore[attr-defined]
    assert len(graph.node("nozzle_tip_2").meshes) > 0  # type: ignore[attr-defined]


def test_main_nodes_have_meshes(graph: object) -> None:
    for name in ("head", "gantry_y", "beam_x", "carriage_x", "rail", "f1", "table", "pump", "safety"):
        assert len(graph.node(name).meshes) > 0, name  # type: ignore[attr-defined]


def test_all_meshes_have_geometry(graph: object) -> None:
    for node in graph.nodes():  # type: ignore[attr-defined]
        for mesh, material in node.meshes:
            assert mesh.n_points > 0, node.name
            assert mesh.n_faces > 0, node.name
            assert isinstance(material, str) and material
