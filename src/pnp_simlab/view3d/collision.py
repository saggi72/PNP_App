"""3D collision checks between the moving head volume and fixed obstacles.

The head volume is an axis aligned box around the nozzles, the part on the
nozzle and the head camera at the current Z. Obstacles are axis aligned boxes
of fixed parts (feeders, PCB clamps, nozzle changer, tall placed parts).
A sweep check samples the straight XY path before a move so a collision is
reported before the head reaches the obstacle.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pnp_simlab.engine.events import EventLog
from pnp_simlab.view3d.scene import Layer, SceneGraph

# mặc định — sửa khi cần đúng kích thước đầu máy thật.
HEAD_HALF_WIDTH_MM = 60.0
HEAD_HALF_DEPTH_MM = 30.0
SWEEP_STEPS = 20
COLLISION_CATEGORY = "collision"


@dataclass(frozen=True)
class Box3D:
    """Axis aligned box in machine millimetres."""

    x0: float
    y0: float
    z0: float
    x1: float
    y1: float
    z1: float

    @classmethod
    def from_bounds(cls, bounds: tuple[float, ...]) -> Box3D:
        """Build a box from pyvista bounds (xmin, xmax, ymin, ymax, zmin, zmax)."""
        return cls(bounds[0], bounds[2], bounds[4], bounds[1], bounds[3], bounds[5])

    def intersects(self, other: Box3D) -> bool:
        """True when the two boxes overlap on every axis."""
        return (
            self.x0 < other.x1
            and self.x1 > other.x0
            and self.y0 < other.y1
            and self.y1 > other.y0
            and self.z0 < other.z1
            and self.z1 > other.z0
        )


def head_volume(
    x_mm: float,
    y_mm: float,
    z_min_mm: float,
    z_max_mm: float,
    half_width_mm: float = HEAD_HALF_WIDTH_MM,
    half_depth_mm: float = HEAD_HALF_DEPTH_MM,
) -> Box3D:
    """Head volume box centred on (x, y) between the given Z limits."""
    return Box3D(
        x_mm - half_width_mm,
        y_mm - half_depth_mm,
        z_min_mm,
        x_mm + half_width_mm,
        y_mm + half_depth_mm,
        z_max_mm,
    )


def obstacles_from_graph(graph: SceneGraph) -> list[tuple[str, Box3D]]:
    """Fixed obstacles: feeder, PCB and head layer nodes with meshes."""
    obstacles: list[tuple[str, Box3D]] = []
    for node in graph.nodes():
        if node.layer not in (Layer.FEEDER, Layer.PCB, Layer.HEAD):
            continue
        if not node.meshes:
            continue
        world = graph.world_matrix(node.name)
        for mesh, _material in node.meshes:
            bounds = np.array(mesh.bounds)
            corners = np.array(
                [
                    [bounds[i], bounds[j], bounds[k], 1.0]
                    for i in (0, 1)
                    for j in (2, 3)
                    for k in (4, 5)
                ]
            )
            transformed = (world @ corners.T).T[:, :3]
            box = Box3D(
                float(transformed[:, 0].min()),
                float(transformed[:, 1].min()),
                float(transformed[:, 2].min()),
                float(transformed[:, 0].max()),
                float(transformed[:, 1].max()),
                float(transformed[:, 2].max()),
            )
            obstacles.append((node.name, box))
    return obstacles


class CollisionChecker:
    """Checks the head volume against fixed obstacles."""

    def __init__(self, obstacles: list[tuple[str, Box3D]]) -> None:
        self.obstacles = obstacles

    def check(self, volume: Box3D) -> list[str]:
        """Names of obstacles overlapping the volume."""
        return [name for name, box in self.obstacles if volume.intersects(box)]

    def sweep(
        self,
        start_xy: tuple[float, float],
        end_xy: tuple[float, float],
        z_min_mm: float,
        z_max_mm: float,
        steps: int = SWEEP_STEPS,
    ) -> list[str]:
        """First obstacle hit along the straight XY path, empty when clear."""
        for step in range(steps + 1):
            t = step / steps
            x = start_xy[0] + (end_xy[0] - start_xy[0]) * t
            y = start_xy[1] + (end_xy[1] - start_xy[1]) * t
            hits = self.check(head_volume(x, y, z_min_mm, z_max_mm))
            if hits:
                return hits
        return []


def report_collision(events: EventLog, sim_time: float, names: list[str]) -> None:
    """Write a collision event into the engine log."""
    if not names:
        return
    events.add(sim_time, COLLISION_CATEGORY, "collision with " + ", ".join(names))
