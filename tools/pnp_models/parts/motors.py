"""Động cơ bước: NEMA 17/23 closed-loop và NEMA 8/11 trục rỗng."""
from __future__ import annotations

from typing import Any

import trimesh

from tools.pnp_models.lib import primitives
from tools.pnp_models.lib.export import ModelSpec, PartNode

# (cạnh vuông, khoảng lỗ, gờ, trục) theo catalog NEMA phổ biến.
NEMA_SIZES = {
    "NEMA17": (42.3, 31.0, 22.0, 5.0),
    "NEMA23": (56.4, 47.14, 38.1, 8.0),
    "NEMA11": (28.2, 23.0, 22.0, 0.0),
    "NEMA8": (20.3, 16.0, 0.0, 0.0),
}


def _flange_holes(square: float, spacing: float, detailed: bool) -> trimesh.Trimesh | None:
    """4 lỗ ren trên mặt bích."""
    if not detailed:
        return None
    holes = []
    half = spacing / 2.0
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            hole = primitives.cylinder(1.6, 12.0, sections=16)
            hole.apply_translation([sx * half, sy * half, -6.0])
            holes.append(hole)
    return primitives.merge(holes)


def _closed_loop_motor(
    cfg: dict[str, Any], model: str, body_mm: float, encoder_mm: float, shaft_mm: float, detailed: bool
) -> list[PartNode]:
    """Động cơ closed-loop: thân + nắp đen + hộp encoder + trục + connector."""
    square, spacing, boss, shaft_diameter = NEMA_SIZES[model]
    half = square / 2.0
    body = primitives.beveled_box((square, square, body_mm), bevel=1.0)
    body.apply_translation([0.0, 0.0, -body_mm / 2.0])
    nodes = [PartNode("body", body, "aluminum_anodized")]
    cap_front = primitives.beveled_box((square, square, 3.0), bevel=0.8)
    cap_front.apply_translation([0.0, 0.0, -1.5])
    cap_back = primitives.beveled_box((square, square, 3.0), bevel=0.8)
    cap_back.apply_translation([0.0, 0.0, -body_mm + 1.5])
    nodes.append(PartNode("end_cap_front", cap_front, "plastic_black"))
    nodes.append(PartNode("end_cap_back", cap_back, "plastic_black"))
    encoder = primitives.beveled_box((square, square, encoder_mm), bevel=1.0)
    encoder.apply_translation([0.0, 0.0, -body_mm - encoder_mm / 2.0])
    nodes.append(PartNode("encoder_box", encoder, "plastic_black"))
    boss_mesh = primitives.cylinder(boss / 2.0, 2.0, sections=32)
    boss_mesh.apply_translation([0.0, 0.0, 1.0])
    nodes.append(PartNode("boss", boss_mesh, "aluminum_raw"))
    shaft = primitives.cylinder(shaft_diameter / 2.0, shaft_mm, sections=24)
    shaft.apply_translation([0.0, 0.0, shaft_mm / 2.0])
    nodes.append(PartNode("shaft", shaft, "steel_ground"))
    connector = primitives.beveled_box((14.0, 10.0, 12.0), bevel=0.6)
    connector.apply_translation([half - 2.0, 0.0, -body_mm - encoder_mm / 2.0])
    nodes.append(PartNode("connector", connector, "plastic_black"))
    if detailed:
        stator = primitives.beveled_box((square - 4.0, square - 4.0, 2.0), bevel=0.5)
        stator.apply_translation([0.0, 0.0, -body_mm / 2.0])
        nodes.append(PartNode("stator_steel", stator, "steel_black_oxide"))
        holes = _flange_holes(square, spacing, detailed=True)
        if holes is not None:
            nodes.append(PartNode("flange_holes", holes, "steel_black_oxide"))
    return nodes


def _hollow_motor(
    cfg: dict[str, Any], model: str, body_mm: float, bore_mm: float, detailed: bool
) -> list[PartNode]:
    """Động cơ trục rỗng: thân vuông + lỗ xuyên tâm trục."""
    square, spacing, boss, _shaft = NEMA_SIZES[model]
    body = primitives.beveled_box((square, square, body_mm), bevel=0.8)
    body.apply_translation([0.0, 0.0, -body_mm / 2.0])
    bore = primitives.cylinder(bore_mm / 2.0, body_mm + 4.0, sections=24)
    bore.apply_translation([0.0, 0.0, -body_mm / 2.0])
    body = primitives.boolean_difference(body, bore)
    nodes = [PartNode("body", body, "aluminum_anodized")]
    cap_front = primitives.beveled_box((square, square, 2.5), bevel=0.6)
    cap_front.apply_translation([0.0, 0.0, -1.25])
    cap_back = primitives.beveled_box((square, square, 2.5), bevel=0.6)
    cap_back.apply_translation([0.0, 0.0, -body_mm + 1.25])
    nodes.append(PartNode("end_cap_front", cap_front, "plastic_black"))
    nodes.append(PartNode("end_cap_back", cap_back, "plastic_black"))
    if boss > 0.0:
        boss_mesh = primitives.cylinder(boss / 2.0, 2.0, sections=32)
        boss_mesh.apply_translation([0.0, 0.0, 1.0])
        boss_mesh = primitives.boolean_difference(
            boss_mesh, primitives.cylinder(bore_mm / 2.0, 4.0, sections=24)
        )
        nodes.append(PartNode("boss", boss_mesh, "aluminum_raw"))
    if detailed:
        holes = _flange_holes(square, spacing, detailed=True)
        if holes is not None:
            nodes.append(PartNode("flange_holes", holes, "steel_black_oxide"))
    return nodes


def _motor_spec(
    model_id: str,
    ten: str,
    dot: str,
    nodes_standard: list[PartNode],
    nodes_hd: list[PartNode],
    params: dict[str, Any],
    anchors: dict[str, dict[str, list[float]]],
    assumptions: list[str],
) -> ModelSpec:
    bbox = primitives.bbox_of([part.mesh for part in nodes_standard])
    return ModelSpec(
        id=model_id,
        ten=ten,
        dot=dot,
        nhom="motion" if dot == "G2" else "head",
        kieu_goc="cuc_bo",
        goc="Tâm mặt bích",
        truc="Trục ra +Z",
        chuyen_dong="none",
        simlab_node="motion" if dot == "G2" else "head",
        anchors=anchors,
        vat_lieu=sorted({part.material for part in nodes_standard}),
        extra_materials=[],
        params=params,
        nguon_kich_thuoc="Catalog NEMA phổ biến (kích thước mặt bích, khoảng lỗ, gờ, trục)",
        assumptions=assumptions,
        expected_bbox=bbox,
        standard=nodes_standard,
        hd=nodes_hd,
        catalog_checks=[
            ("cạnh mặt bích", float(nodes_standard[0].mesh.extents[0]), NEMA_SIZES[params["model"]][0]),
        ],
    )


def build_motor_nema17_cl(cfg: dict[str, Any]) -> ModelSpec:
    """Động cơ NEMA 17 closed-loop."""
    motors = cfg["motion"]["motors"]
    body = float(motors["nema17_body_mm"])
    encoder = float(motors["nema17_encoder_mm"])
    shaft = float(motors["nema17_shaft_mm"])
    standard = _closed_loop_motor(cfg, "NEMA17", body, encoder, shaft, detailed=False)
    hd = _closed_loop_motor(cfg, "NEMA17", body, encoder, shaft, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    return _motor_spec(
        "motion/motor_nema17_cl",
        "Động cơ bước NEMA 17 closed-loop",
        "G2",
        standard,
        hd,
        {"model": "NEMA17", "body_mm": body, "encoder_mm": encoder, "shaft_mm": shaft},
        {"shaft_end": {"pos": [0.0, 0.0, bbox[1][2]]}},
        ["Chiều dài thân và hộp encoder lấy từ config, đo lại theo hàng thật"],
    )


def build_motor_nema23_cl(cfg: dict[str, Any]) -> ModelSpec:
    """Động cơ NEMA 23 closed-loop."""
    motors = cfg["motion"]["motors"]
    body = float(motors["body_mm"])
    encoder = float(motors["encoder_mm"])
    shaft = float(motors["shaft_mm"])
    standard = _closed_loop_motor(cfg, "NEMA23", body, encoder, shaft, detailed=False)
    hd = _closed_loop_motor(cfg, "NEMA23", body, encoder, shaft, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    return _motor_spec(
        "motion/motor_nema23_cl",
        "Động cơ bước NEMA 23 closed-loop",
        "G2",
        standard,
        hd,
        {"model": "NEMA23", "body_mm": body, "encoder_mm": encoder, "shaft_mm": shaft},
        {"shaft_end": {"pos": [0.0, 0.0, bbox[1][2]]}},
        ["Chiều dài thân và hộp encoder lấy từ config, đo lại theo hàng thật"],
    )


def build_motor_nema8_hollow(cfg: dict[str, Any]) -> ModelSpec:
    """Động cơ NEMA 8 trục rỗng."""
    body = float(cfg["head"]["rotary"]["motor_body_mm"])
    standard = _hollow_motor(cfg, "NEMA8", body, 8.0, detailed=False)
    hd = _hollow_motor(cfg, "NEMA8", body, 8.0, detailed=True)
    return _motor_spec(
        "head/motor_nema8_hollow",
        "Động cơ bước NEMA 8 trục rỗng",
        "G3",
        standard,
        hd,
        {"model": "NEMA8", "body_mm": body, "bore_mm": 8.0},
        {"bore_top": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, 1.0]}},
        ["Đường kính lỗ xuyên tâm trục lấy mặc định 8 mm, đo lại theo hàng thật"],
    )


def build_motor_nema11_hollow(cfg: dict[str, Any]) -> ModelSpec:
    """Động cơ NEMA 11 trục rỗng."""
    body = float(cfg["head"]["z_axis"]["motor_body_mm"])
    standard = _hollow_motor(cfg, "NEMA11", body, 10.0, detailed=False)
    hd = _hollow_motor(cfg, "NEMA11", body, 10.0, detailed=True)
    return _motor_spec(
        "head/motor_nema11_hollow",
        "Động cơ bước NEMA 11 trục rỗng",
        "G3",
        standard,
        hd,
        {"model": "NEMA11", "body_mm": body, "bore_mm": 10.0},
        {"bore_top": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, 1.0]}},
        ["Đường kính lỗ xuyên tâm trục lấy mặc định 10 mm, đo lại theo hàng thật"],
    )


def build_all(cfg: dict[str, Any]) -> list[ModelSpec]:
    """Toàn bộ động cơ (G2 + G3)."""
    return [
        build_motor_nema17_cl(cfg),
        build_motor_nema23_cl(cfg),
        build_motor_nema8_hollow(cfg),
        build_motor_nema11_hollow(cfg),
    ]
