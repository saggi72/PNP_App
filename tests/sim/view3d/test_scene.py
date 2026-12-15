"""Tests of the scene graph: parent-child matrices and the kinematic chain."""
from __future__ import annotations

import numpy as np
import pytest

from pnp_simlab.view3d.scene import (
    Layer,
    SceneGraph,
    add_kinematic_chain,
    compose,
    kinematic_chain,
    rotation_z,
    translation,
)


def test_world_matrix_is_product_of_chain() -> None:
    graph = SceneGraph()
    graph.add_node("base", local_matrix=translation(10.0, 20.0, 0.0))
    graph.add_node("child", parent="base", local_matrix=translation(5.0, 0.0, 2.0))
    graph.add_node(
        "grandchild", parent="child", local_matrix=compose(translation(0.0, 3.0, 0.0), rotation_z(90.0))
    )
    world = graph.world_matrix("grandchild")
    expected = compose(
        translation(10.0, 20.0, 0.0),
        translation(5.0, 0.0, 2.0),
        translation(0.0, 3.0, 0.0),
        rotation_z(90.0),
    )
    assert np.allclose(world, expected)
    assert np.allclose(world[:3, 3], [15.0, 23.0, 2.0])


def test_world_matrix_rotates_child_offset() -> None:
    graph = SceneGraph()
    graph.add_node("base", local_matrix=rotation_z(90.0))
    graph.add_node("child", parent="base", local_matrix=translation(10.0, 0.0, 0.0))
    world = graph.world_matrix("child")
    assert np.allclose(world[:3, 3], [0.0, 10.0, 0.0], atol=1e-9)


def test_set_local_matrix_updates_world() -> None:
    graph = SceneGraph()
    graph.add_node("base")
    graph.add_node("child", parent="base")
    graph.set_local_matrix("child", translation(1.0, 2.0, 3.0))
    assert np.allclose(graph.world_matrix("child")[:3, 3], [1.0, 2.0, 3.0])


def test_duplicate_and_unknown_parent_raise() -> None:
    graph = SceneGraph()
    graph.add_node("base")
    with pytest.raises(ValueError):
        graph.add_node("base")
    with pytest.raises(KeyError):
        graph.add_node("orphan", parent="missing")
    with pytest.raises(KeyError):
        graph.node("missing")


def test_layers_and_meshes() -> None:
    graph = SceneGraph()
    graph.add_node("frame", layer=Layer.FRAME)
    graph.add_node("head", layer=Layer.HEAD)
    graph.add_mesh("head", object(), "aluminum_anodized")
    assert [node.name for node in graph.nodes_in_layer(Layer.HEAD)] == ["head"]
    assert graph.node("head").meshes[0][1] == "aluminum_anodized"
    assert "head" in graph and len(graph) == 2


def test_kinematic_chain_order() -> None:
    names = kinematic_chain(2)
    assert names[:5] == ["base", "gantry_y", "beam_x", "carriage_x", "head"]
    assert names[5:] == [
        "z1",
        "rotate_a",
        "nozzle_tip_1",
        "component_1",
        "z2",
        "rotate_b",
        "nozzle_tip_2",
        "component_2",
    ]
    graph = SceneGraph()
    add_kinematic_chain(graph, 2)
    trunk = ["base", "gantry_y", "beam_x", "carriage_x", "head"]
    for child, parent in zip(trunk[1:], trunk[:-1], strict=True):
        assert graph.node(child).parent == parent
    for index in range(2):
        branch = names[5 + index * 4 : 9 + index * 4]
        assert graph.node(branch[0]).parent == "head"
        for child, parent in zip(branch[1:], branch[:-1], strict=True):
            assert graph.node(child).parent == parent
    assert graph.node("head").layer is Layer.HEAD
    assert graph.node("gantry_y").layer is Layer.MOTION
