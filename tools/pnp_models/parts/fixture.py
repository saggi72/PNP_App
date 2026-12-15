"""Đợt G6 — Giữ PCB: bàn kẹp mép chỉnh được và chốt đỡ dưới board."""
from __future__ import annotations

from typing import Any

from tools.pnp_models.lib import primitives
from tools.pnp_models.lib.export import ModelSpec, PartNode


def _clamp_table_nodes(cfg: dict[str, Any], detailed: bool) -> list[PartNode]:
    """Bàn kẹp: khung đế + 4 kẹp mép + ray chỉnh cỡ board."""
    board_x, board_y, _board_z = (float(value) for value in cfg["fixture"]["max_board_mm"])
    nodes: list[PartNode] = []
    base = primitives.beveled_box((board_x + 40.0, board_y + 40.0, 10.0), bevel=1.0)
    base.apply_translation([board_x / 2.0, board_y / 2.0, -35.0])
    nodes.append(PartNode("base", base, "aluminum_anodized"))
    for name, x, y, sx, sy in (
        ("rail_left", -10.0, board_y / 2.0, 10.0, board_y + 40.0),
        ("rail_right", board_x + 10.0, board_y / 2.0, 10.0, board_y + 40.0),
        ("rail_front", board_x / 2.0, -10.0, board_x + 40.0, 10.0),
        ("rail_back", board_x / 2.0, board_y + 10.0, board_x + 40.0, 10.0),
    ):
        rail = primitives.beveled_box((sx, sy, 14.0), bevel=0.6)
        rail.apply_translation([x, y, -23.0])
        nodes.append(PartNode(name, rail, "aluminum_anodized"))
    for index, (x, y) in enumerate(
        ((0.0, 0.0), (board_x, 0.0), (0.0, board_y), (board_x, board_y)), start=1
    ):
        clamp = primitives.beveled_box((20.0, 20.0, 8.0), bevel=0.6)
        clamp.apply_translation([x, y, -4.0])
        nodes.append(PartNode(f"clamp_{index}", clamp, "steel_black_oxide"))
        jaw = primitives.beveled_box((16.0, 6.0, 4.0), bevel=0.4)
        jaw.apply_translation([x, y, 0.0])
        nodes.append(PartNode(f"jaw_{index}", jaw, "rubber_black"))
    if detailed:
        holes = []
        for index in range(8):
            hole = primitives.cylinder(2.5, 12.0, sections=16)
            hole.apply_translation([-10.0 + index * (board_x + 20.0) / 7.0, -10.0, -23.0])
            holes.append(hole)
        nodes.append(PartNode("rail_holes", primitives.merge(holes), "steel_black_oxide"))
    return nodes


def build_pcb_clamp_table(cfg: dict[str, Any]) -> ModelSpec:
    """Bàn kẹp mép chỉnh được cỡ board, gốc tại góc trước-trái vị trí board."""
    board_x, board_y, board_z = (float(value) for value in cfg["fixture"]["max_board_mm"])
    standard = _clamp_table_nodes(cfg, detailed=False)
    hd = _clamp_table_nodes(cfg, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    return ModelSpec(
        id="fixture/pcb_clamp_table",
        ten="Bàn kẹp PCB",
        dot="G6",
        nhom="fixture",
        kieu_goc="cuc_bo",
        goc="Góc trước-trái vị trí board, tại mặt trên board",
        truc="+X sang phải, +Y vào trong, +Z lên",
        chuyen_dong="none",
        simlab_node="table",
        anchors={
            "board_origin": {"pos": [0.0, 0.0, 0.0]},
            "board_center": {"pos": [board_x / 2.0, board_y / 2.0, 0.0]},
        },
        vat_lieu=["aluminum_anodized", "steel_black_oxide", "rubber_black"],
        extra_materials=[],
        params={"max_board_mm": [board_x, board_y, board_z]},
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 (mặc định)",
        assumptions=["Kích thước kẹp và ray chỉnh lấy theo mặc định"],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng bàn", float(bbox[1][0] - bbox[0][0]), board_x + 40.0),
        ],
    )


def build_support_pin(cfg: dict[str, Any]) -> ModelSpec:
    """Chốt đỡ dưới board."""
    pin = primitives.cylinder(3.0, 26.0, sections=24)
    pin.apply_translation([0.0, 0.0, 17.0])
    base = primitives.cylinder(5.0, 4.0, sections=24)
    base.apply_translation([0.0, 0.0, 2.0])
    body = primitives.boolean_union([pin, base])
    standard = [PartNode("body", body, "plastic_black")]
    hd_body = body.copy()
    tip = primitives.cylinder(1.5, 4.0, sections=16)
    tip.apply_translation([0.0, 0.0, 30.0])
    hd_body = primitives.boolean_union([hd_body, tip])
    hd = [PartNode("body", hd_body, "plastic_black")]
    return ModelSpec(
        id="fixture/support_pin",
        ten="Chốt đỡ board",
        dot="G6",
        nhom="fixture",
        kieu_goc="cuc_bo",
        goc="Tâm đáy",
        truc="+Z hướng lên",
        chuyen_dong="none",
        simlab_node="fixture",
        anchors={"base_center": {"pos": [0.0, 0.0, 0.0]}, "top": {"pos": [0.0, 0.0, 30.0]}},
        vat_lieu=["plastic_black"],
        extra_materials=[],
        params={"diameter_mm": 6.0, "height_mm": 30.0},
        nguon_kich_thuoc="Chốt đỡ board phổ biến (mặc định)",
        assumptions=["Đường kính và chiều cao chốt lấy theo mặc định"],
        expected_bbox=((-5.0, -5.0, 0.0), (5.0, 5.0, 30.0)),
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("cao chốt", float(body.extents[2]), 30.0),
        ],
    )


def build_all(cfg: dict[str, Any]) -> list[ModelSpec]:
    """Toàn bộ mô hình đợt G6 phần fixture."""
    return [build_pcb_clamp_table(cfg), build_support_pin(cfg)]
