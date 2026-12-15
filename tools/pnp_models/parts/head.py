"""Đợt G3 — Đầu máy: tấm đầu máy, trượt Z, khớp quay chân không,
đầu gá nozzle Juki và các nozzle Juki 501–506."""
from __future__ import annotations

from typing import Any

import numpy as np
import trimesh

from tools.pnp_models.lib import primitives
from tools.pnp_models.lib.export import ModelSpec, PartNode
from tools.pnp_models.parts import motors

# Đường kính tip ngoài / trong theo mã nozzle (503 theo catalog, còn lại ASSUMPTION).
NOZZLE_TIPS = {
    "501": (0.7, 0.4),
    "502": (0.8, 0.5),
    "503": (1.0, 0.6),
    "504": (1.3, 0.8),
    "505": (1.6, 1.0),
    "506": (2.0, 1.2),
}

PLATE_Z_BOTTOM = 112.0
PLATE_THICKNESS = 8.0
MOTOR_HEIGHT = 30.0
RAIL_BOTTOM = 45.0


def _head_base_nodes(cfg: dict[str, Any], detailed: bool) -> list[PartNode]:
    """Tấm đầu máy + gá camera + stator 2 cụm Z + ray Z + van hút/thổi + cảm biến."""
    head = cfg["head"]
    plate_x, plate_y, plate_z = (float(value) for value in head["plate_mm"])
    spacing = float(head["nozzle_spacing_x_mm"])
    plate_top = PLATE_Z_BOTTOM + plate_z
    nodes: list[PartNode] = []

    plate = primitives.beveled_box((plate_x, plate_y, plate_z), bevel=1.0)
    plate.apply_translation([spacing / 2.0, 0.0, PLATE_Z_BOTTOM + plate_z / 2.0])
    nodes.append(PartNode("plate", plate, "aluminum_anodized"))

    for index, x in enumerate((0.0, spacing), start=1):
        motor_nodes = motors._hollow_motor(cfg, "NEMA11", MOTOR_HEIGHT, 10.0, detailed=detailed)
        for part in motor_nodes:
            mesh = part.mesh.copy()
            mesh.apply_translation([x, 0.0, plate_top + MOTOR_HEIGHT])
            nodes.append(PartNode(f"z_motor_{index}_{part.node}", mesh, part.material))
        rail = primitives.beveled_box((7.0, 7.0, plate_top - RAIL_BOTTOM), bevel=0.4)
        rail.apply_translation([x, -20.0, (plate_top + RAIL_BOTTOM) / 2.0])
        nodes.append(PartNode(f"z_rail_{index}", rail, "steel_ground"))

    valve = primitives.beveled_box((30.0, 20.0, 20.0), bevel=0.8)
    valve.apply_translation([-40.0, 20.0, plate_top + 10.0])
    nodes.append(PartNode("vacuum_valve", valve, "plastic_black"))
    sensor = primitives.beveled_box((18.0, 18.0, 18.0), bevel=0.6)
    sensor.apply_translation([-40.0, -20.0, plate_top + 9.0])
    nodes.append(PartNode("pressure_sensor", sensor, "plastic_black"))
    connector = primitives.cylinder(4.0, 12.0, sections=16)
    connector.apply_translation([-40.0, 32.0, plate_top + 6.0])
    nodes.append(PartNode("tube_connector", connector, "nickel_terminal"))

    mount = primitives.beveled_box((40.0, 40.0, 6.0), bevel=0.6)
    mount.apply_translation([-50.0, 0.0, PLATE_Z_BOTTOM - 3.0])
    nodes.append(PartNode("top_cam_mount", mount, "aluminum_anodized"))
    if detailed:
        holes = []
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                hole = primitives.cylinder(2.5, plate_z + 2.0, sections=16)
                hole.apply_translation([spacing / 2.0 + sx * 45.0, sy * 30.0, PLATE_Z_BOTTOM + plate_z / 2.0])
                holes.append(hole)
        plate_holes = primitives.merge(holes)
        nodes.append(PartNode("plate_holes", plate_holes, "steel_black_oxide"))
    return nodes


def build_head_base(cfg: dict[str, Any]) -> ModelSpec:
    """Tấm đầu máy phay CNC + gá camera + phần cố định 2 cụm Z."""
    standard = _head_base_nodes(cfg, detailed=False)
    hd = _head_base_nodes(cfg, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    spacing = float(cfg["head"]["nozzle_spacing_x_mm"])
    return ModelSpec(
        id="head/head_base",
        ten="Tấm đầu máy",
        dot="G3",
        nhom="head",
        kieu_goc="may_home",
        goc="Gốc vùng làm việc trên mặt tấm đế, đầu máy ở home",
        truc="Z hướng lên",
        chuyen_dong="none",
        simlab_node="head",
        anchors={
            "nozzle1_axis": {"pos": [0.0, 0.0, RAIL_BOTTOM], "dir": [0.0, 0.0, -1.0]},
            "nozzle2_axis": {"pos": [spacing, 0.0, RAIL_BOTTOM], "dir": [0.0, 0.0, -1.0]},
            "top_cam_mount": {"pos": [-50.0, 0.0, PLATE_Z_BOTTOM - 6.0]},
        },
        vat_lieu=["aluminum_anodized", "plastic_black", "steel_ground", "nickel_terminal"],
        extra_materials=[],
        params={
            "plate_mm": [float(value) for value in cfg["head"]["plate_mm"]],
            "nozzle_spacing_x_mm": spacing,
            "tip_home_height_mm": float(cfg["motion"]["tip_home_height_mm"]),
        },
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 + catalog NEMA 11",
        assumptions=[
            "Vị trí van hút/thổi và cảm biến áp suất lấy theo mặc định, đo lại theo hàng thật",
            "Chiều dài ray Z đủ cho hành trình 30 mm + cụm nozzle",
        ],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng tấm", float(standard[0].mesh.extents[0]), float(cfg["head"]["plate_mm"][0])),
        ],
    )


def _z_slide_nodes(cfg: dict[str, Any], detailed: bool) -> list[PartNode]:
    """Phần trượt Z: tấm trượt + con trượt MGN7 + động cơ NEMA 8 trục rỗng
    + khớp quay chân không + lò xo đệm, ở vị trí home."""
    head = cfg["head"]
    motor_body = float(head["rotary"]["motor_body_mm"])
    plate_top = PLATE_Z_BOTTOM + PLATE_THICKNESS
    slide_bottom = plate_top - 30.0
    nodes: list[PartNode] = []

    plate = primitives.beveled_box((30.0, 50.0, 6.0), bevel=0.6)
    plate.apply_translation([0.0, 0.0, slide_bottom + 3.0])
    nodes.append(PartNode("slide_plate", plate, "aluminum_anodized"))

    carriage = primitives.beveled_box((30.8, 17.0, 8.0), bevel=0.5)
    carriage.apply_translation([0.0, -20.0, slide_bottom + 4.0])
    nodes.append(PartNode("z_carriage", carriage, "steel_black_oxide"))

    motor_nodes = motors._hollow_motor(cfg, "NEMA8", motor_body, 8.0, detailed=detailed)
    for part in motor_nodes:
        mesh = part.mesh.copy()
        mesh.apply_translation([0.0, 0.0, slide_bottom + 6.0 + motor_body])
        nodes.append(PartNode(f"rotary_motor_{part.node}", mesh, part.material))

    joint = primitives.cylinder(8.0, 15.0, sections=24)
    joint.apply_translation([0.0, 0.0, slide_bottom - 7.5])
    nodes.append(PartNode("rotary_joint", joint, "nickel_terminal"))

    spring = primitives.helical_thread(length=12.0, radius=6.0, pitch=3.0, depth=0.8)
    spring.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2.0, [0.0, 1.0, 0.0]))
    spring.apply_translation([0.0, 0.0, slide_bottom - 6.0])
    nodes.append(PartNode("spring", spring, "steel_ground"))
    return nodes


def build_z_slide(cfg: dict[str, Any], index: int) -> ModelSpec:
    """Một cụm trượt Z (Z1 hoặc Z2)."""
    standard = _z_slide_nodes(cfg, detailed=False)
    hd = _z_slide_nodes(cfg, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    letter = "a" if index == 1 else "b"
    return ModelSpec(
        id=f"head/z_slide_{index}",
        ten=f"Cụm trượt Z{index}",
        dot="G3",
        nhom="head",
        kieu_goc="may_home",
        goc="Gốc vùng làm việc trên mặt tấm đế, trượt ở home",
        truc="Chạy theo +Z",
        chuyen_dong=f"Z{index}",
        simlab_node=f"z{index}",
        anchors={
            f"{letter}_axis": {"pos": [0.0, 0.0, bbox[0][2]], "dir": [0.0, 0.0, -1.0]},
        },
        vat_lieu=["aluminum_anodized", "steel_black_oxide", "nickel_terminal", "steel_ground"],
        extra_materials=[],
        params={"motor": "NEMA8", "motor_body_mm": float(cfg["head"]["rotary"]["motor_body_mm"])},
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 + catalog NEMA 8",
        assumptions=["Kích thước tấm trượt và lò xo đệm lấy theo mặc định"],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng tấm trượt", float(standard[0].mesh.extents[0]), 30.0),
        ],
    )


def build_rotary_vacuum_joint(cfg: dict[str, Any]) -> ModelSpec:
    """Khớp quay chân không."""
    body = primitives.cylinder(8.0, 20.0, sections=32)
    body.apply_translation([0.0, 0.0, 0.0])
    fitting = primitives.cylinder(3.0, 10.0, sections=16, axis="X")
    fitting.apply_translation([8.0, 0.0, 0.0])
    joint = primitives.boolean_union([body, fitting])
    standard = [PartNode("body", joint, "nickel_terminal")]
    hd_body = joint.copy()
    bore = primitives.cylinder(3.0, 24.0, sections=16)
    hd_body = primitives.boolean_difference(hd_body, bore)
    hd = [PartNode("body", hd_body, "nickel_terminal")]
    return ModelSpec(
        id="head/rotary_vacuum_joint",
        ten="Khớp quay chân không",
        dot="G3",
        nhom="head",
        kieu_goc="cuc_bo",
        goc="Trên trục quay",
        truc="Trục theo +Z",
        chuyen_dong="none",
        simlab_node="head",
        anchors={"axis": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, 1.0]}},
        vat_lieu=["nickel_terminal"],
        extra_materials=[],
        params={"body_diameter_mm": 16.0, "length_mm": 20.0},
        nguon_kich_thuoc="Khớp quay chân không phổ biến (mặc định)",
        assumptions=["Kích thước thân và đầu nối lấy theo cỡ phổ biến"],
        expected_bbox=((-8.0, -8.0, -10.0), (13.0, 8.0, 10.0)),
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("đường kính thân", float(body.extents[0]), 16.0),
        ],
    )


def build_nozzle_holder(cfg: dict[str, Any]) -> ModelSpec:
    """Đầu gá nozzle Juki 500, khóa bi lò xo."""
    head = cfg["head"]
    diameter = float(head["holder_diameter_mm"])
    length = float(head["holder_length_mm"])
    body = primitives.cylinder(diameter / 2.0, length, sections=32)
    body.apply_translation([0.0, 0.0, length / 2.0])
    collar = primitives.cylinder(diameter / 2.0 + 2.0, 6.0, sections=32)
    collar.apply_translation([0.0, 0.0, length - 8.0])
    holder = primitives.boolean_union([body, collar])
    standard = [PartNode("body", holder, "aluminum_anodized")]
    hd_body = holder.copy()
    seat = primitives.cylinder(3.0, 12.0, sections=16)
    seat.apply_translation([0.0, 0.0, 4.0])
    hd_body = primitives.boolean_difference(hd_body, seat)
    ball = primitives.cylinder(1.5, 6.0, sections=12, axis="X")
    ball.apply_translation([diameter / 2.0, 0.0, length - 10.0])
    hd_body = primitives.boolean_union([hd_body, ball])
    hd = [PartNode("body", hd_body, "aluminum_anodized")]
    return ModelSpec(
        id="head/nozzle_holder_juki",
        ten="Đầu gá nozzle Juki 500",
        dot="G3",
        nhom="head",
        kieu_goc="cuc_bo",
        goc="Tâm mặt dưới (chỗ cắm nozzle)",
        truc="Trục theo +Z",
        chuyen_dong="A/B",
        simlab_node="a1",
        anchors={
            "nozzle_seat": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, 1.0]},
            "rotation_axis": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, 1.0]},
        },
        vat_lieu=["aluminum_anodized"],
        extra_materials=[],
        params={"diameter_mm": diameter, "length_mm": length},
        nguon_kich_thuoc="Đầu gá nozzle Juki 500 (mặc định theo đặc tả)",
        assumptions=["Đường kính và chiều dài đầu gá lấy theo config, đo lại theo hàng thật"],
        expected_bbox=((-diameter / 2.0 - 2.0, -diameter / 2.0 - 2.0, 0.0), (diameter / 2.0 + 2.0, diameter / 2.0 + 2.0, length)),
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("đường kính thân", float(body.extents[0]), diameter),
        ],
    )


def _nozzle_mesh(code: str, length: float, detailed: bool) -> trimesh.Trimesh:
    """Nozzle Juki: đầu côn ở gốc, thân trụ, lỗ hút thông suốt."""
    tip_outer, tip_inner = NOZZLE_TIPS[code]
    profile = [
        (0.0, 0.0),
        (tip_outer / 2.0, 0.0),
        (1.5, 6.0),
        (2.0, 6.0),
        (2.0, length),
        (0.0, length),
    ]
    body = primitives.revolve(profile, sections=32)
    bore = primitives.cylinder(tip_inner / 2.0, length + 2.0, sections=16)
    bore.apply_translation([0.0, 0.0, length / 2.0])
    body = primitives.boolean_difference(body, bore)
    if detailed:
        groove = primitives.tube(2.2, 1.9, 1.0, sections=24)
        groove.apply_translation([0.0, 0.0, length - 4.0])
        body = primitives.boolean_difference(body, groove)
    return body


def build_nozzle(cfg: dict[str, Any], code: str) -> ModelSpec:
    """Một nozzle Juki theo mã."""
    length = float(cfg["head"]["nozzle_length_mm"])
    tip_outer, tip_inner = NOZZLE_TIPS[code]
    standard = _nozzle_mesh(code, length, detailed=False)
    hd = _nozzle_mesh(code, length, detailed=True)
    return ModelSpec(
        id=f"head/nozzle_juki_{code}",
        ten=f"Nozzle Juki {code}",
        dot="G3",
        nhom="head",
        kieu_goc="cuc_bo",
        goc="Tâm mặt đầu tip (điểm chạm linh kiện)",
        truc="Trục theo +Z, toàn bộ Z ≥ 0",
        chuyen_dong="A/B",
        simlab_node="nozzle_tip",
        anchors={
            "tip": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, -1.0]},
            "seat": {"pos": [0.0, 0.0, length], "dir": [0.0, 0.0, 1.0]},
        },
        vat_lieu=["steel_ground"],
        extra_materials=[],
        params={
            "code": code,
            "tip_outer_mm": tip_outer,
            "tip_inner_mm": tip_inner,
            "length_mm": length,
        },
        nguon_kich_thuoc="Bảng nozzle Juki trong config (503 theo catalog, còn lại ASSUMPTION)",
        assumptions=(
            ["Đường kính tip 503 theo catalog Juki"]
            if code == "503"
            else [f"Đường kính tip {code} là ASSUMPTION — đo lại trên hàng thật"]
        ),
        expected_bbox=((-2.0, -2.0, 0.0), (2.0, 2.0, length)),
        standard=[PartNode("body", standard, "steel_ground")],
        hd=[PartNode("body", hd, "steel_ground")],
        catalog_checks=[
            ("dài nozzle", float(standard.extents[2]), length),
        ],
    )


def build_all(cfg: dict[str, Any]) -> list[ModelSpec]:
    """Toàn bộ mô hình đợt G3."""
    specs = [
        build_head_base(cfg),
        build_z_slide(cfg, 1),
        build_z_slide(cfg, 2),
        motors.build_motor_nema8_hollow(cfg),
        motors.build_motor_nema11_hollow(cfg),
        build_rotary_vacuum_joint(cfg),
        build_nozzle_holder(cfg),
    ]
    for code in NOZZLE_TIPS:
        specs.append(build_nozzle(cfg, code))
    return specs
