"""Hình học cơ sở: hộp vát cạnh, trụ, ống, đùn biên dạng, tròn xoay,
ren xoắn, mảng lỗ và mũi tên.

Mọi hàm trả về trimesh.Trimesh, đơn vị mm, Z hướng lên trừ khi có ghi chú.
"""
from __future__ import annotations

import warnings

import numpy as np
import trimesh
from shapely.geometry import Point, Polygon

BOOLEAN_ENGINE = "manifold"


def merge(meshes: list[trimesh.Trimesh]) -> trimesh.Trimesh:
    """Gộp nhiều lưới thành một lưới duy nhất."""
    return trimesh.util.concatenate(meshes)


def bbox_of(meshes: list[trimesh.Trimesh]) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Bounding box gộp của nhiều lưới: (min, max)."""
    bounds = np.array([mesh.bounds for mesh in meshes])
    low = bounds[:, 0].min(axis=0)
    high = bounds[:, 1].max(axis=0)
    return (
        (float(low[0]), float(low[1]), float(low[2])),
        (float(high[0]), float(high[1]), float(high[2])),
    )


def boolean_difference(a: trimesh.Trimesh, b: trimesh.Trimesh) -> trimesh.Trimesh:
    """Trừ khối b khỏi a; lỗi thì trả lại a và cảnh báo."""
    try:
        return trimesh.boolean.difference([a, b], engine=BOOLEAN_ENGINE)
    except Exception as exc:  # noqa: BLE001 - boolean lỗi không được làm hỏng mô hình
        warnings.warn(f"boolean difference failed, keeping the plain shape: {exc}")
        return a


def boolean_union(meshes: list[trimesh.Trimesh]) -> trimesh.Trimesh:
    """Hợp nhiều khối; lỗi thì gộp lưới thô và cảnh báo."""
    try:
        return trimesh.boolean.union(meshes, engine=BOOLEAN_ENGINE)
    except Exception as exc:  # noqa: BLE001 - boolean lỗi không được làm hỏng mô hình
        warnings.warn(f"boolean union failed, concatenating instead: {exc}")
        return merge(meshes)


def boolean_intersection(meshes: list[trimesh.Trimesh]) -> trimesh.Trimesh:
    """Giao nhiều khối; lỗi thì trả khối đầu tiên và cảnh báo."""
    try:
        return trimesh.boolean.intersection(meshes, engine=BOOLEAN_ENGINE)
    except Exception as exc:  # noqa: BLE001 - boolean lỗi không được làm hỏng mô hình
        warnings.warn(f"boolean intersection failed, keeping the first shape: {exc}")
        return meshes[0]


def box(size: tuple[float, float, float]) -> trimesh.Trimesh:
    """Hộp đặc tâm tại gốc."""
    return trimesh.creation.box(extents=size)


def _octagon(half_a: float, half_b: float, cut: float) -> Polygon:
    """Hình vuông nửa cạnh (half_a, half_b) vát 4 góc theo cut."""
    return Polygon(
        [
            (half_a, half_b - cut),
            (half_a - cut, half_b),
            (-(half_a - cut), half_b),
            (-half_a, half_b - cut),
            (-half_a, -(half_b - cut)),
            (-(half_a - cut), -half_b),
            (half_a - cut, -half_b),
            (half_a, -(half_b - cut)),
        ]
    )


def beveled_box(size: tuple[float, float, float], bevel: float = 0.5) -> trimesh.Trimesh:
    """Hộp tâm tại gốc, vát đều 12 cạnh và 8 góc.

    Dựng bằng giao của 3 lăng trụ bát giác theo X, Y, Z — không cần scipy.
    """
    sx, sy, sz = (float(value) for value in size)
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    c = min(float(bevel), hx * 0.9, hy * 0.9, hz * 0.9)
    prism_z = trimesh.creation.extrude_polygon(_octagon(hx, hy, c), height=sz)
    prism_z.apply_translation([0.0, 0.0, -sz / 2.0])
    # Xoay quanh Y đổi chỗ trục X và Z, nên tiết diện phải là (hz, hy).
    prism_x = trimesh.creation.extrude_polygon(_octagon(hz, hy, c), height=sx)
    prism_x.apply_translation([0.0, 0.0, -sx / 2.0])
    prism_x.apply_transform(
        trimesh.transformations.rotation_matrix(np.pi / 2.0, [0.0, 1.0, 0.0])
    )
    prism_y = trimesh.creation.extrude_polygon(_octagon(hx, hz, c), height=sy)
    prism_y.apply_translation([0.0, 0.0, -sy / 2.0])
    prism_y.apply_transform(
        trimesh.transformations.rotation_matrix(-np.pi / 2.0, [1.0, 0.0, 0.0])
    )
    return boolean_intersection([prism_z, prism_x, prism_y])


def _align_z(mesh: trimesh.Trimesh, axis: str) -> trimesh.Trimesh:
    """Xoay một lưới dựng theo +Z sang trục X hoặc Y."""
    if axis == "Z":
        return mesh
    if axis == "X":
        matrix = trimesh.transformations.rotation_matrix(np.pi / 2.0, [0.0, 1.0, 0.0])
    elif axis == "Y":
        matrix = trimesh.transformations.rotation_matrix(-np.pi / 2.0, [1.0, 0.0, 0.0])
    else:
        raise ValueError(f"unknown axis {axis!r}")
    mesh.apply_transform(matrix)
    return mesh


def cylinder(
    radius: float, height: float, sections: int = 32, axis: str = "Z"
) -> trimesh.Trimesh:
    """Trụ đặc tâm tại gốc, dựng theo +Z rồi xoay theo trục yêu cầu."""
    mesh = trimesh.creation.cylinder(radius=radius, height=height, sections=sections)
    return _align_z(mesh, axis)


def tube(
    outer_radius: float,
    inner_radius: float,
    height: float,
    sections: int = 32,
    axis: str = "Z",
) -> trimesh.Trimesh:
    """Ống rỗng tâm tại gốc, dựng theo +Z rồi xoay theo trục yêu cầu."""
    mesh = trimesh.creation.annulus(
        r_min=inner_radius, r_max=outer_radius, height=height, sections=sections
    )
    return _align_z(mesh, axis)


def cone(
    radius: float, height: float, sections: int = 32, axis: str = "Z"
) -> trimesh.Trimesh:
    """Nón đặc: đáy tại z = 0, đỉnh tại z = height (trước khi xoay trục)."""
    mesh = trimesh.creation.cone(radius=radius, height=height, sections=sections)
    return _align_z(mesh, axis)


def extrude_profile(points: list[tuple[float, float]], height: float) -> trimesh.Trimesh:
    """Đùn một biên dạng kín trong mặt XY từ z = 0 lên z = height."""
    polygon = Polygon(points)
    if not polygon.is_valid:
        polygon = polygon.buffer(0)
    return trimesh.creation.extrude_polygon(polygon, height=height)


def revolve(profile: list[tuple[float, float]], sections: int = 64) -> trimesh.Trimesh:
    """Tròn xoay quanh trục Z từ biên dạng (bán kính, cao độ)."""
    return trimesh.creation.revolve(np.array(profile, dtype=float), sections=sections)


def helical_thread(
    length: float,
    radius: float,
    pitch: float,
    depth: float,
    points_per_turn: int = 16,
    sides: int = 8,
) -> trimesh.Trimesh:
    """Ren xoắn ốc quanh trục X: ống tròn quấn theo đường helix.

    Gốc tại mặt đầu x = 0, ren chạy theo +X tới x = length.
    """
    turns = length / pitch
    count = max(int(turns * points_per_turn), 2)
    t = np.linspace(0.0, length, count)
    angle = 2.0 * np.pi * t / pitch
    path = np.column_stack([t, radius * np.cos(angle), radius * np.sin(angle)])
    circle = Point(0.0, 0.0).buffer(depth / 2.0, resolution=max(sides // 4, 1))
    return trimesh.creation.sweep_polygon(circle, path)


def hole_array(
    mesh: trimesh.Trimesh,
    positions: list[tuple[float, float, float]],
    radius: float,
    height: float,
    axis: str = "Z",
) -> trimesh.Trimesh:
    """Khoét một mảng lỗ trụ tại các vị trí cho trước."""
    holes = []
    for position in positions:
        hole = cylinder(radius, height, sections=24, axis=axis)
        hole.apply_translation(position)
        holes.append(hole)
    if not holes:
        return mesh
    return boolean_difference(mesh, merge(holes))


def arrow(
    length: float,
    shaft_radius: float,
    head_radius: float,
    head_length: float,
    axis: str = "Z",
    sections: int = 24,
) -> trimesh.Trimesh:
    """Mũi tên từ gốc tới length theo trục yêu cầu: thân trụ + đầu nón."""
    shaft_length = max(length - head_length, 0.1)
    shaft = trimesh.creation.cylinder(
        radius=shaft_radius, height=shaft_length, sections=sections
    )
    shaft.apply_translation([0.0, 0.0, shaft_length / 2.0])
    head = trimesh.creation.cone(
        radius=head_radius, height=head_length, sections=sections
    )
    head.apply_translation([0.0, 0.0, shaft_length])
    mesh = boolean_union([shaft, head])
    return _align_z(mesh, axis)
