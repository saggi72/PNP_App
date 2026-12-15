"""Mô hình kiểm tra: trục hiệu chuẩn (khối 10 mm + 3 mũi tên 30 mm).

Dùng để kiểm tra SimLab đọc đúng đơn vị (mm) và hướng trục (+X, +Y, +Z).
"""
from __future__ import annotations

from typing import Any

import trimesh

from tools.pnp_models.lib import primitives
from tools.pnp_models.lib.export import ModelSpec, PartNode

AXES = (
    ("X", "helper_red"),
    ("Y", "helper_green"),
    ("Z", "helper_blue"),
)


def _tick_rings(
    positions: list[float], outer_radius: float, inner_radius: float, axis: str
) -> list[trimesh.Trimesh]:
    """Vòng đánh dấu quanh thân mũi tên tại các vị trí cho trước."""
    rings = []
    for position in positions:
        ring = primitives.tube(
            outer_radius=outer_radius,
            inner_radius=inner_radius,
            height=0.6,
            sections=24,
            axis=axis,
        )
        offset = [0.0, 0.0, 0.0]
        offset["XYZ".index(axis)] = position
        ring.apply_translation(offset)
        rings.append(ring)
    return rings


def build_calib_axes(cfg: dict[str, Any]) -> ModelSpec:
    """Dựng mô hình helper/calib_axes từ cấu hình."""
    helper = cfg["helper"]["calib_axes"]
    cube_size = float(helper["cube_mm"])
    arrow_length = float(helper["arrow_length_mm"])
    shaft_radius = float(helper["arrow_shaft_radius_mm"])
    head_radius = float(helper["arrow_head_radius_mm"])
    head_length = float(helper["arrow_head_length_mm"])
    tick_positions = [float(value) for value in helper["tick_positions_mm"]]

    cube = primitives.beveled_box((cube_size, cube_size, cube_size), bevel=0.4)
    standard = [PartNode("cube", cube, "aluminum_raw")]
    hd = [PartNode("cube", cube.copy(), "aluminum_raw")]

    for axis, material in AXES:
        arrow = primitives.arrow(
            length=arrow_length,
            shaft_radius=shaft_radius,
            head_radius=head_radius,
            head_length=head_length,
            axis=axis,
        )
        standard.append(PartNode(f"arrow_{axis.lower()}", arrow, material))
        rings = _tick_rings(
            tick_positions,
            outer_radius=shaft_radius + 0.5,
            inner_radius=shaft_radius,
            axis=axis,
        )
        hd_arrow = primitives.boolean_union([arrow.copy(), *rings])
        hd.append(PartNode(f"arrow_{axis.lower()}", hd_arrow, material))

    half = cube_size / 2.0
    expected_bbox = (
        (-half, -half, -half),
        (arrow_length, arrow_length, arrow_length),
    )
    anchors = {
        "origin": {"pos": [0.0, 0.0, 0.0]},
        "x_tip": {"pos": [arrow_length, 0.0, 0.0]},
        "y_tip": {"pos": [0.0, arrow_length, 0.0]},
        "z_tip": {"pos": [0.0, 0.0, arrow_length]},
    }
    catalog_checks = [
        ("cạnh khối", float(cube.extents[0]), cube_size),
        ("dài mũi tên X", float(standard[1].mesh.extents[0]), arrow_length),
        ("dài mũi tên Y", float(standard[2].mesh.extents[1]), arrow_length),
        ("dài mũi tên Z", float(standard[3].mesh.extents[2]), arrow_length),
    ]
    return ModelSpec(
        id="helper/calib_axes",
        ten="Trục hiệu chuẩn",
        dot="G0",
        nhom="helper",
        kieu_goc="cuc_bo",
        goc="Tâm khối lập phương tại gốc tọa độ",
        truc="+X đỏ, +Y xanh lá, +Z xanh dương",
        chuyen_dong="none",
        simlab_node="helper",
        anchors=anchors,
        vat_lieu=["aluminum_raw", "helper_red", "helper_green", "helper_blue"],
        extra_materials=["helper_red", "helper_green", "helper_blue"],
        params={
            "cube_mm": cube_size,
            "arrow_length_mm": arrow_length,
            "arrow_shaft_radius_mm": shaft_radius,
            "arrow_head_radius_mm": head_radius,
            "arrow_head_length_mm": head_length,
            "tick_positions_mm": tick_positions,
        },
        nguon_kich_thuoc="Đặc tả bộ mô hình mục G0 (kích thước kiểm tra, không theo catalog)",
        assumptions=[
            "Kích thước khối 10 mm và mũi tên 30 mm là quy ước kiểm tra, không cần đo lại",
        ],
        expected_bbox=expected_bbox,
        standard=standard,
        hd=hd,
        catalog_checks=catalog_checks,
    )


def build_all(cfg: dict[str, Any]) -> list[ModelSpec]:
    """Toàn bộ mô hình đợt G0."""
    return [build_calib_axes(cfg)]
