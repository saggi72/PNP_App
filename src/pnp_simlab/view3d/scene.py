"""Scene graph of the 3D view.

A :class:`SceneGraph` holds named :class:`SceneNode` objects. Each node has a
parent name, a local 4x4 matrix (mm, Z up), a display :class:`Layer` and a list
of ``(mesh, material_name)`` pairs. World matrices are the product of the local
matrices from the root down to the node.

The kinematic chain of the machine is::

    base -> gantry_y -> beam_x -> carriage_x -> head
         -> z1 -> rotate_a -> nozzle_tip_1 -> component_1
         -> z2 -> rotate_b -> nozzle_tip_2 -> component_2

Nozzle letters are A, B, C, D for nozzle indexes 0..3.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import numpy as np


class Layer(str, Enum):
    """Display layers of the 3D scene."""

    FRAME = "frame"
    MOTION = "motion"
    HEAD = "head"
    FEEDER = "feeder"
    PCB = "pcb"
    COVER = "cover"
    HELPERS = "helpers"


def translation(x_mm: float, y_mm: float, z_mm: float) -> np.ndarray:
    """4x4 translation matrix in millimetres."""
    matrix = np.eye(4)
    matrix[0, 3] = x_mm
    matrix[1, 3] = y_mm
    matrix[2, 3] = z_mm
    return matrix


def rotation_x(deg: float) -> np.ndarray:
    """4x4 rotation matrix around X in degrees."""
    rad = np.deg2rad(deg)
    cos, sin = np.cos(rad), np.sin(rad)
    matrix = np.eye(4)
    matrix[1, 1] = cos
    matrix[1, 2] = -sin
    matrix[2, 1] = sin
    matrix[2, 2] = cos
    return matrix


def rotation_y(deg: float) -> np.ndarray:
    """4x4 rotation matrix around Y in degrees."""
    rad = np.deg2rad(deg)
    cos, sin = np.cos(rad), np.sin(rad)
    matrix = np.eye(4)
    matrix[0, 0] = cos
    matrix[0, 2] = sin
    matrix[2, 0] = -sin
    matrix[2, 2] = cos
    return matrix


def rotation_z(deg: float) -> np.ndarray:
    """4x4 rotation matrix around Z in degrees."""
    rad = np.deg2rad(deg)
    cos, sin = np.cos(rad), np.sin(rad)
    matrix = np.eye(4)
    matrix[0, 0] = cos
    matrix[0, 1] = -sin
    matrix[1, 0] = sin
    matrix[1, 1] = cos
    return matrix


def compose(*matrices: np.ndarray) -> np.ndarray:
    """Multiply matrices left to right (parent first)."""
    result = np.eye(4)
    for matrix in matrices:
        result = result @ matrix
    return result


@dataclass
class SceneNode:
    """One named node of the scene graph."""

    name: str
    parent: str | None = None
    local_matrix: np.ndarray = field(default_factory=lambda: np.eye(4))
    layer: Layer = Layer.FRAME
    meshes: list[tuple[Any, str]] = field(default_factory=list)
    detail_meshes: list[tuple[Any, str]] = field(default_factory=list)
    children: list[str] = field(default_factory=list)
    visible: bool = True


class SceneGraph:
    """Named nodes with parent links and local 4x4 matrices."""

    def __init__(self) -> None:
        self._nodes: dict[str, SceneNode] = {}

    def add_node(
        self,
        name: str,
        parent: str | None = None,
        local_matrix: np.ndarray | None = None,
        layer: Layer = Layer.FRAME,
    ) -> SceneNode:
        """Create a node; the parent must already exist."""
        if name in self._nodes:
            raise ValueError(f"node {name!r} already exists")
        if parent is not None and parent not in self._nodes:
            raise KeyError(f"parent node {parent!r} does not exist")
        node = SceneNode(
            name=name,
            parent=parent,
            local_matrix=np.eye(4) if local_matrix is None else np.array(local_matrix),
            layer=layer,
        )
        self._nodes[name] = node
        if parent is not None:
            self._nodes[parent].children.append(name)
        return node

    def add_mesh(self, node_name: str, mesh: Any, material: str) -> None:
        """Attach a mesh with a material name to a node."""
        self.node(node_name).meshes.append((mesh, material))

    def add_detail_mesh(self, node_name: str, mesh: Any, material: str) -> None:
        """Attach a mesh that is only shown at the highest level of detail."""
        self.node(node_name).detail_meshes.append((mesh, material))

    def set_local_matrix(self, name: str, matrix: np.ndarray) -> None:
        """Replace the local matrix of a node."""
        self.node(name).local_matrix = np.array(matrix)

    def node(self, name: str) -> SceneNode:
        """Return a node by name."""
        try:
            return self._nodes[name]
        except KeyError:
            raise KeyError(f"unknown node {name!r}") from None

    def world_matrix(self, name: str) -> np.ndarray:
        """Product of local matrices from the root down to the node."""
        chain: list[SceneNode] = []
        current: SceneNode | None = self.node(name)
        while current is not None:
            chain.append(current)
            current = None if current.parent is None else self._nodes[current.parent]
        result = np.eye(4)
        for node in reversed(chain):
            result = result @ node.local_matrix
        return result

    def nodes(self) -> list[SceneNode]:
        """All nodes in insertion order."""
        return list(self._nodes.values())

    def nodes_in_layer(self, layer: Layer) -> list[SceneNode]:
        """All nodes of one display layer."""
        return [node for node in self._nodes.values() if node.layer is layer]

    def __contains__(self, name: object) -> bool:
        return name in self._nodes

    def __len__(self) -> int:
        return len(self._nodes)


NOZZLE_LETTERS = ("A", "B", "C", "D")
PLACED_NODE = "placed_parts"


def kinematic_chain(nozzle_count: int) -> list[str]:
    """Node names of the kinematic chain, parent before child.

    Every nozzle hangs from the head: ``head -> z1 -> rotate_a ->
    nozzle_tip_1 -> component_1`` and the same branch for the next nozzle.
    """
    names = ["base", "gantry_y", "beam_x", "carriage_x", "head"]
    for index in range(nozzle_count):
        letter = NOZZLE_LETTERS[index]
        names.extend(
            [
                f"z{index + 1}",
                f"rotate_{letter.lower()}",
                f"nozzle_tip_{index + 1}",
                f"component_{index + 1}",
            ]
        )
    return names


def add_kinematic_chain(graph: SceneGraph, nozzle_count: int) -> list[str]:
    """Create the kinematic chain nodes with identity matrices."""
    names = kinematic_chain(nozzle_count)
    layers = {
        "base": Layer.FRAME,
        "gantry_y": Layer.MOTION,
        "beam_x": Layer.MOTION,
        "carriage_x": Layer.MOTION,
        "head": Layer.HEAD,
    }
    if "base" not in graph:
        graph.add_node("base", layer=layers["base"])
    parent = "base"
    for name in ("gantry_y", "beam_x", "carriage_x", "head"):
        if name not in graph:
            graph.add_node(name, parent=parent, layer=layers[name])
        parent = name
    for index in range(nozzle_count):
        letter = NOZZLE_LETTERS[index]
        branch = [
            f"z{index + 1}",
            f"rotate_{letter.lower()}",
            f"nozzle_tip_{index + 1}",
            f"component_{index + 1}",
        ]
        branch_parent = "head"
        for name in branch:
            if name not in graph:
                graph.add_node(name, parent=branch_parent, layer=Layer.HEAD)
            branch_parent = name
    return names
