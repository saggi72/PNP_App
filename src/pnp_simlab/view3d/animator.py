"""Animate the scene graph from engine snapshots.

The animator only reads state: it never touches the engine. Each
:meth:`Animator.update` interpolates axis positions between snapshots and
updates node matrices; meshes are never rebuilt per frame. Placed components
are merged into one mesh per material and rebuilt only when the placement
count changes.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pyvista as pv

from pnp_simlab.engine.world import PartPose, PlacementResult
from pnp_simlab.view3d.builder import (
    BEAM_Z_MM,
    GANTRY_Z_MM,
    HEAD_Z_MM,
    NOZZLE_HANG_MM,
)
from pnp_simlab.view3d.geometry.head import HeadPlateParams
from pnp_simlab.view3d.geometry.nozzle import NozzleParams
from pnp_simlab.view3d.geometry.packages import PACKAGE_SIZES_MM, PackageParams, package_body
from pnp_simlab.view3d.scene import Layer, SceneGraph, rotation_x, rotation_z, translation

INTERPOLATION_TIME_S = 0.1
PLACED_NODE = "placed_parts"


@dataclass
class Snapshot:
    """Everything the 3D view needs from the engine at one instant."""

    axes: dict[str, float] = field(default_factory=dict)
    actuators: dict[str, bool] = field(default_factory=dict)
    nozzle_parts: dict[int, PartPose | None] = field(default_factory=dict)
    feeder_advance: dict[str, float] = field(default_factory=dict)
    placements: list[PlacementResult] = field(default_factory=list)
    sim_time: float = 0.0


def package_kind_for(part_code: str) -> str:
    """Map a part code such as ``R0603`` to a package kind such as ``0603``."""
    for kind in PACKAGE_SIZES_MM:
        if part_code.endswith(kind):
            return kind
    return "0603"


class Animator:
    """Applies snapshots to the scene graph."""

    def __init__(
        self,
        graph: SceneGraph,
        nozzle_count: int = 2,
        pcb_origin_mm: tuple[float, float] = (0.0, 0.0),
        pcb_top_z_mm: float = 1.6,
    ) -> None:
        self.graph = graph
        self.nozzle_count = nozzle_count
        self.pcb_origin_mm = pcb_origin_mm
        self.pcb_top_z_mm = pcb_top_z_mm
        self._current_axes: dict[str, float] = {}
        self._package_cache: dict[str, pv.PolyData] = {}
        self._placed_count = -1
        self.feeder_advance: dict[str, float] = {}
        self.actuators: dict[str, bool] = {}
        if PLACED_NODE not in graph:
            graph.add_node(PLACED_NODE, parent="base", layer=Layer.PCB)

    def update(self, snapshot: Snapshot, dt: float = INTERPOLATION_TIME_S) -> None:
        """Interpolate axes towards the snapshot and refresh node matrices."""
        alpha = 1.0 if dt >= INTERPOLATION_TIME_S else max(0.0, dt) / INTERPOLATION_TIME_S
        for name, target in snapshot.axes.items():
            current = self._current_axes.get(name, target)
            self._current_axes[name] = current + (target - current) * alpha
        self.actuators = dict(snapshot.actuators)
        self.feeder_advance = dict(snapshot.feeder_advance)
        self._apply_axes()
        self._apply_nozzle_parts(snapshot.nozzle_parts)
        self._apply_placements(snapshot.placements)

    def _apply_axes(self) -> None:
        axes = self._current_axes
        self.graph.set_local_matrix(
            "gantry_y", translation(0.0, axes.get("Y", 0.0), GANTRY_Z_MM)
        )
        self.graph.set_local_matrix(
            "beam_x", translation(axes.get("X", 0.0), 0.0, BEAM_Z_MM - GANTRY_Z_MM)
        )
        self.graph.set_local_matrix("carriage_x", np.eye(4))
        self.graph.set_local_matrix("head", translation(0.0, 0.0, HEAD_Z_MM - BEAM_Z_MM))
        plate_thickness = HeadPlateParams().thickness_mm
        for index in range(self.nozzle_count):
            letter = "abcd"[index]
            z_name = f"z{index + 1}"
            z_value = axes.get(z_name.upper(), 0.0)
            node = self.graph.node(z_name)
            offset = node.local_matrix[:3, 3].copy()
            self.graph.set_local_matrix(
                z_name,
                translation(offset[0], offset[1], -plate_thickness + z_value),
            )
            rotation_axis = letter.upper()
            self.graph.set_local_matrix(
                f"rotate_{letter}",
                translation(0.0, 0.0, -self._z_travel(index)) @ rotation_z(axes.get(rotation_axis, 0.0)),
            )
            self.graph.set_local_matrix(
                f"nozzle_tip_{index + 1}", translation(0.0, 0.0, -NOZZLE_HANG_MM)
            )

    def _z_travel(self, index: int) -> float:
        node = self.graph.node(f"z{index + 1}")
        mesh = node.meshes[0][0] if node.meshes else None
        if mesh is not None:
            return float(mesh.bounds[4] * -1.0)
        return 30.0

    def _apply_nozzle_parts(self, parts: dict[int, PartPose | None]) -> None:
        nozzle_length = NozzleParams().length_mm
        for index in range(self.nozzle_count):
            name = f"component_{index + 1}"
            part = parts.get(index)
            node = self.graph.node(name)
            if part is None:
                node.visible = False
                continue
            matrix = translation(part.x_mm, part.y_mm, -nozzle_length) @ rotation_z(part.rotation_deg)
            if part.standing:
                matrix = matrix @ rotation_x(90.0)
            node.visible = True
            self.graph.set_local_matrix(name, matrix)

    def _package_mesh(self, part_code: str) -> pv.PolyData:
        mesh = self._package_cache.get(part_code)
        if mesh is None:
            mesh = package_body(PackageParams(kind=package_kind_for(part_code)))  # type: ignore[arg-type]
            self._package_cache[part_code] = mesh
        return mesh

    def _apply_placements(self, placements: list[PlacementResult]) -> None:
        if len(placements) == self._placed_count:
            return
        self._placed_count = len(placements)
        node = self.graph.node(PLACED_NODE)
        node.meshes.clear()
        if not placements:
            return
        merged: pv.PolyData | None = None
        for placement in placements:
            mesh = self._package_mesh(placement.part_code).copy()
            mesh.translate(
                (
                    self.pcb_origin_mm[0] + placement.actual_x_mm,
                    self.pcb_origin_mm[1] + placement.actual_y_mm,
                    self.pcb_top_z_mm,
                ),
                inplace=True,
            )
            merged = mesh if merged is None else merged.merge(mesh)
        assert merged is not None
        node.meshes.append((merged, "ceramic_body"))
