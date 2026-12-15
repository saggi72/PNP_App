"""Đợt G2 — Truyền động XY: ray, con trượt, vít me, gối đỡ, khớp nối,
cảm biến khe quang, cụm gantry Y và carriage X."""
from __future__ import annotations

from typing import Any

import numpy as np
import trimesh

from tools.pnp_models.lib import primitives
from tools.pnp_models.lib.export import ModelSpec, PartNode
from tools.pnp_models.parts import motors

# (rộng, cao, bước lỗ) theo catalog HIWIN.
RAIL_SIZES = {
    "MGN7": (7.0, 5.0, 15.0),
    "MGN12": (12.0, 8.0, 25.0),
    "MGN15": (15.0, 10.0, 40.0),
    "HGR15": (15.0, 15.0, 60.0),
    "HGR20": (20.0, 17.5, 60.0),
}

# (rộng, cao từ đáy ray tới mặt trên, dài) theo catalog HIWIN.
CARRIAGE_SIZES = {
    "MGN7H": (17.0, 8.0, 30.8),
    "MGN12H": (27.0, 13.0, 45.4),
    "MGN15H": (32.0, 16.0, 58.8),
    "HGH15CA": (34.0, 28.0, 61.4),
    "HGH20CA": (44.0, 30.0, 77.5),
}

RAIL_OF_CARRIAGE = {
    "MGN7H": "MGN7",
    "MGN12H": "MGN12",
    "MGN15H": "MGN15",
    "HGH15CA": "HGR15",
    "HGH20CA": "HGR20",
}


def _rail_mesh(model: str, length: float, detailed: bool) -> trimesh.Trimesh:
    """Ray dẫn hướng: thân + lỗ bắt vít (Chi tiết: lỗ khoét + rãnh bi hai bên)."""
    width, height, pitch = RAIL_SIZES[model]
    body = primitives.beveled_box((length, width, height), bevel=0.5)
    body.apply_translation([length / 2.0, 0.0, height / 2.0])
    positions = []
    x = pitch / 2.0
    while x < length - pitch / 2.0:
        positions.append((x, 0.0, height / 2.0))
        x += pitch
    body = primitives.hole_array(body, positions, radius=2.5, height=height + 2.0)
    if detailed:
        counterbores = []
        for position in positions:
            bore = primitives.cylinder(4.75, 5.0, sections=20)
            bore.apply_translation([position[0], position[1], height - 2.5])
            counterbores.append(bore)
        body = primitives.boolean_difference(body, primitives.merge(counterbores))
        grooves = []
        for side in (-1.0, 1.0):
            groove = primitives.cylinder(1.5, length, sections=16, axis="X")
            groove.apply_translation([length / 2.0, side * width / 2.0, height * 0.55])
            grooves.append(groove)
        body = primitives.boolean_difference(body, primitives.merge(grooves))
    return body


def build_rail(cfg: dict[str, Any], model: str, length: float) -> ModelSpec:
    """Một ray dẫn hướng rời."""
    width, height, pitch = RAIL_SIZES[model]
    standard = _rail_mesh(model, length, detailed=False)
    hd = _rail_mesh(model, length, detailed=True)
    return ModelSpec(
        id=f"motion/rail_{model}_L{int(length)}",
        ten=f"Ray dẫn hướng {model} dài {int(length)} mm",
        dot="G2",
        nhom="motion",
        kieu_goc="cuc_bo",
        goc="Tâm mặt đáy ray tại đầu ray",
        truc="Ray chạy theo +X",
        chuyen_dong="none",
        simlab_node="motion",
        anchors={
            "start_bottom": {"pos": [0.0, 0.0, 0.0]},
            "end_bottom": {"pos": [length, 0.0, 0.0]},
            "top_center": {"pos": [length / 2.0, 0.0, height]},
        },
        vat_lieu=["steel_ground"],
        extra_materials=[],
        params={"model": model, "length_mm": length, "hole_pitch_mm": pitch},
        nguon_kich_thuoc="Catalog HIWIN (rộng, cao, bước lỗ theo mã ray)",
        assumptions=["Đường kính lỗ bắt vít lấy theo cỡ vít phổ biến của mã ray"],
        expected_bbox=((0.0, -width / 2.0, 0.0), (length, width / 2.0, height)),
        standard=[PartNode("body", standard, "steel_ground")],
        hd=[PartNode("body", hd, "steel_ground")],
        catalog_checks=[
            ("rộng ray", float(standard.extents[1]), width),
            ("cao ray", float(standard.extents[2]), height),
        ],
    )


def _carriage_mesh(model: str, detailed: bool) -> trimesh.Trimesh:
    """Con trượt: thân + phớt hai đầu + vú mỡ (Chi tiết: 4 lỗ ren mặt trên)."""
    width, height, length = CARRIAGE_SIZES[model]
    body = primitives.beveled_box((length, width, height), bevel=1.0)
    body.apply_translation([0.0, 0.0, -height / 2.0])
    seals = []
    for side in (-1.0, 1.0):
        seal = primitives.beveled_box((3.0, width - 2.0, height - 2.0), bevel=0.5)
        seal.apply_translation([side * (length / 2.0 - 1.5), 0.0, -height / 2.0])
        seals.append(seal)
    body = primitives.boolean_union([body, *seals])
    nipple = primitives.cylinder(3.0, 6.0, sections=16, axis="X")
    nipple.apply_translation([length / 2.0 + 3.0, 0.0, -height * 0.6])
    body = primitives.boolean_union([body, nipple])
    if detailed:
        holes = []
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                hole = primitives.cylinder(2.5, 8.0, sections=16)
                hole.apply_translation([sx * length * 0.25, sy * width * 0.25, -2.0])
                holes.append(hole)
        body = primitives.boolean_difference(body, primitives.merge(holes))
    return body


def build_carriage(cfg: dict[str, Any], model: str) -> ModelSpec:
    """Một con trượt rời."""
    width, height, length = CARRIAGE_SIZES[model]
    rail = RAIL_OF_CARRIAGE[model]
    standard = _carriage_mesh(model, detailed=False)
    hd = _carriage_mesh(model, detailed=True)
    return ModelSpec(
        id=f"motion/carriage_{model}",
        ten=f"Con trượt {model}",
        dot="G2",
        nhom="motion",
        kieu_goc="cuc_bo",
        goc="Tâm mặt lắp trên",
        truc="Mặt lắp hướng +Z",
        chuyen_dong="none",
        simlab_node="motion",
        anchors={
            "rail_bottom": {"pos": [0.0, 0.0, -height]},
            "mount_top": {"pos": [0.0, 0.0, 0.0]},
        },
        vat_lieu=["steel_black_oxide", "rubber_black"],
        extra_materials=[],
        params={"model": model, "rail": rail, "width_mm": width, "height_mm": height, "length_mm": length},
        nguon_kich_thuoc="Catalog HIWIN (rộng, cao từ đáy ray tới mặt trên, dài)",
        assumptions=["Vị trí vú mỡ và phớt lấy gần đúng theo ảnh catalog"],
        expected_bbox=((-length / 2.0, -width / 2.0, -height), (length / 2.0 + 6.0, width / 2.0, 0.0)),
        standard=[PartNode("body", standard, "steel_black_oxide")],
        hd=[PartNode("body", hd, "steel_black_oxide")],
        catalog_checks=[
            ("rộng con trượt", float(standard.extents[1]), width),
            ("cao con trượt", float(standard.extents[2]), height),
        ],
    )


def _shaft_mesh(length: float, detailed: bool) -> trimesh.Trimesh:
    """Trục vít me SFU1605: Ø16, hai đầu gia công bậc Ø12 cho gối BK12/BF12."""
    end = 20.0
    main = primitives.cylinder(8.0, length - 2.0 * end, sections=32, axis="X")
    main.apply_translation([length / 2.0, 0.0, 0.0])
    stub_a = primitives.cylinder(6.0, end, sections=24, axis="X")
    stub_a.apply_translation([end / 2.0, 0.0, 0.0])
    stub_b = primitives.cylinder(6.0, end, sections=24, axis="X")
    stub_b.apply_translation([length - end / 2.0, 0.0, 0.0])
    shaft = primitives.boolean_union([main, stub_a, stub_b])
    if detailed:
        thread = primitives.helical_thread(
            length=length - 2.0 * end, radius=8.0, pitch=5.0, depth=1.0
        )
        thread.apply_translation([end, 0.0, 0.0])
        shaft = primitives.boolean_union([shaft, thread])
    return shaft


def build_ballscrew_shaft(cfg: dict[str, Any], length: float) -> ModelSpec:
    """Trục vít me SFU1605 rời, xoay được."""
    standard = _shaft_mesh(length, detailed=False)
    hd = _shaft_mesh(length, detailed=True)
    return ModelSpec(
        id=f"motion/ballscrew_shaft_sfu1605_L{int(length)}",
        ten=f"Trục vít me SFU1605 dài {int(length)} mm",
        dot="G2",
        nhom="motion",
        kieu_goc="cuc_bo",
        goc="Trên trục tại mặt đầu phía động cơ",
        truc="Trục theo +X",
        chuyen_dong="none",
        simlab_node="motion",
        anchors={
            "motor_end": {"pos": [0.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0]},
            "free_end": {"pos": [length, 0.0, 0.0], "dir": [1.0, 0.0, 0.0]},
        },
        vat_lieu=["steel_ground"],
        extra_materials=[],
        params={"model": "SFU1605", "length_mm": length, "diameter_mm": 16.0, "pitch_mm": 5.0},
        nguon_kich_thuoc="Catalog vít me SFU1605 (Ø16, bước 5) và gối BK12/BF12",
        assumptions=["Chiều dài đoạn gia công hai đầu lấy mặc định 20 mm"],
        expected_bbox=((0.0, -8.0, -8.0), (length, 8.0, 8.0)),
        standard=[PartNode("shaft", standard, "steel_ground")],
        hd=[PartNode("shaft", hd, "steel_ground")],
        catalog_checks=[
            ("đường kính trục", float(standard.extents[1]), 16.0),
            ("dài trục", float(standard.extents[0]), length),
        ],
    )


def _nut_mesh(detailed: bool) -> list[PartNode]:
    """Đai ốc bi SFU1605 + vỏ DSG16H."""
    body = primitives.cylinder(14.0, 42.0, sections=32, axis="X")
    body.apply_translation([31.0, 0.0, 0.0])
    flange = primitives.cylinder(24.0, 10.0, sections=40, axis="X")
    flange.apply_translation([5.0, 0.0, 0.0])
    housing = primitives.beveled_box((25.0, 70.0, 50.0), bevel=1.0)
    housing.apply_translation([12.5, 0.0, 0.0])
    nut = primitives.boolean_union([body, flange, housing])
    if detailed:
        holes = []
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                hole = primitives.cylinder(3.3, 30.0, sections=16, axis="X")
                hole.apply_translation([12.5, sy * 25.0, sz * 17.0])
                holes.append(hole)
        nut = primitives.boolean_difference(nut, primitives.merge(holes))
    return [PartNode("nut", nut, "steel_black_oxide")]


def build_ballscrew_nut(cfg: dict[str, Any]) -> ModelSpec:
    """Đai ốc bi SFU1605 + vỏ đai ốc DSG16H."""
    standard = _nut_mesh(detailed=False)
    hd = _nut_mesh(detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    return ModelSpec(
        id="motion/ballscrew_nut_sfu1605",
        ten="Đai ốc bi SFU1605 + vỏ DSG16H",
        dot="G2",
        nhom="motion",
        kieu_goc="cuc_bo",
        goc="Trên trục vít tại mặt bích",
        truc="Trục theo +X",
        chuyen_dong="none",
        simlab_node="motion",
        anchors={"screw_axis": {"pos": [0.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0]}},
        vat_lieu=["steel_black_oxide"],
        extra_materials=[],
        params={"model": "SFU1605", "body_diameter_mm": 28.0, "flange_diameter_mm": 48.0, "length_mm": 42.0},
        nguon_kich_thuoc="Catalog đai ốc bi SFU1605 và vỏ DSG16H",
        assumptions=["Kích thước vỏ DSG16H lấy gần đúng theo catalog phổ biến"],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng vỏ DSG16H", float(standard[0].mesh.extents[1]), 70.0),
        ],
    )


def _support_mesh(model: str, detailed: bool) -> list[PartNode]:
    """Gối đỡ BK12/BF12: thân + ổ bi (Chi tiết: vòng bi lộ)."""
    if model == "BK12":
        width, height, thickness, bore = 70.0, 34.0, 25.0, 12.0
    else:
        width, height, thickness, bore = 60.0, 30.0, 20.0, 12.0
    body = primitives.beveled_box((thickness, width, height), bevel=1.0)
    body.apply_translation([-thickness / 2.0, 0.0, 0.0])
    hole = primitives.cylinder(bore / 2.0, thickness + 2.0, sections=24, axis="X")
    hole.apply_translation([-thickness / 2.0, 0.0, 0.0])
    body = primitives.boolean_difference(body, hole)
    nodes = [PartNode("body", body, "steel_black_oxide")]
    if detailed:
        bearing = primitives.tube(bore / 2.0 + 3.0, bore / 2.0, 6.0, sections=24, axis="X")
        bearing.apply_translation([-thickness / 2.0, 0.0, 0.0])
        nodes.append(PartNode("bearing", bearing, "steel_ground"))
    return nodes


def build_support(cfg: dict[str, Any], model: str) -> ModelSpec:
    """Gối đỡ BK12 hoặc BF12."""
    standard = _support_mesh(model, detailed=False)
    hd = _support_mesh(model, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    return ModelSpec(
        id=f"motion/support_{model.lower()}",
        ten=f"Gối đỡ {model}",
        dot="G2",
        nhom="motion",
        kieu_goc="cuc_bo",
        goc="Tâm lỗ ổ tại mặt phía vít me",
        truc="Trục lỗ theo +X",
        chuyen_dong="none",
        simlab_node="motion",
        anchors={
            "bore_center": {"pos": [0.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0]},
            "base_bottom": {"pos": [0.0, 0.0, bbox[0][2]]},
        },
        vat_lieu=["steel_black_oxide", "steel_ground"],
        extra_materials=[],
        params={"model": model},
        nguon_kich_thuoc="Catalog gối đỡ BK12/BF12",
        assumptions=["Chiều dày thân và vị trí lỗ chân lấy gần đúng theo catalog phổ biến"],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng gối", float(standard[0].mesh.extents[1]), 70.0 if model == "BK12" else 60.0),
        ],
    )


def build_coupling(cfg: dict[str, Any]) -> ModelSpec:
    """Khớp nối không rơ 8 x 10."""
    hubs = []
    for side in (-1.0, 1.0):
        hub = primitives.cylinder(12.5, 12.0, sections=32, axis="X")
        hub.apply_translation([side * 9.0, 0.0, 0.0])
        hubs.append(hub)
    body = primitives.boolean_union(hubs)
    standard = [PartNode("body", body, "aluminum_anodized")]
    hd_body = body.copy()
    slots = []
    for side in (-1.0, 1.0):
        slot = primitives.beveled_box((2.0, 20.0, 4.0), bevel=0.3)
        slot.apply_translation([side * 9.0, 0.0, 0.0])
        slots.append(slot)
    hd_body = primitives.boolean_difference(hd_body, primitives.merge(slots))
    hd = [PartNode("body", hd_body, "aluminum_anodized")]
    return ModelSpec(
        id="motion/coupling_8x10",
        ten="Khớp nối không rơ 8 x 10",
        dot="G2",
        nhom="motion",
        kieu_goc="cuc_bo",
        goc="Tâm khớp nối",
        truc="Trục theo +X",
        chuyen_dong="none",
        simlab_node="motion",
        anchors={
            "motor_side": {"pos": [-15.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0]},
            "screw_side": {"pos": [15.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0]},
        },
        vat_lieu=["aluminum_anodized"],
        extra_materials=[],
        params={"bore_motor_mm": 8.0, "bore_screw_mm": 10.0, "outer_mm": 25.0},
        nguon_kich_thuoc="Catalog khớp nối không rơ phổ biến",
        assumptions=["Đường kính ngoài và chiều dài lấy theo cỡ khớp nối 8x10 phổ biến"],
        expected_bbox=((-15.0, -12.5, -12.5), (15.0, 12.5, 12.5)),
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("đường kính ngoài", float(body.extents[1]), 25.0),
        ],
    )


def build_endstop(cfg: dict[str, Any]) -> ModelSpec:
    """Cảm biến khe quang."""
    base = primitives.beveled_box((20.0, 12.0, 6.0), bevel=0.5)
    base.apply_translation([0.0, 0.0, -2.0])
    arm_a = primitives.beveled_box((4.0, 12.0, 8.0), bevel=0.4)
    arm_a.apply_translation([-8.0, 0.0, 2.0])
    arm_b = primitives.beveled_box((4.0, 12.0, 8.0), bevel=0.4)
    arm_b.apply_translation([8.0, 0.0, 2.0])
    body = primitives.boolean_union([base, arm_a, arm_b])
    standard = [PartNode("body", body, "plastic_black")]
    hd_body = body.copy()
    slot = primitives.beveled_box((12.0, 6.0, 3.0), bevel=0.2)
    slot.apply_translation([0.0, 0.0, 2.0])
    hd_body = primitives.boolean_difference(hd_body, slot)
    hd = [PartNode("body", hd_body, "plastic_black")]
    return ModelSpec(
        id="motion/endstop_optical",
        ten="Cảm biến khe quang",
        dot="G2",
        nhom="motion",
        kieu_goc="cuc_bo",
        goc="Tâm khe quang",
        truc="Khe hướng +Z",
        chuyen_dong="none",
        simlab_node="motion",
        anchors={"slot_center": {"pos": [0.0, 0.0, 0.0]}},
        vat_lieu=["plastic_black"],
        extra_materials=[],
        params={"slot_width_mm": 12.0},
        nguon_kich_thuoc="Cảm biến khe quang phổ biến (mặc định)",
        assumptions=["Kích thước thân lấy theo cỡ cảm biến khe quang phổ biến"],
        expected_bbox=((-10.0, -6.0, -5.0), (10.0, 6.0, 6.0)),
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng thân", float(body.extents[0]), 20.0),
        ],
    )


def _gantry_nodes(cfg: dict[str, Any], detailed: bool) -> list[PartNode]:
    """Cụm gantry Y ở vị trí home: dầm X, con trượt Y, ray X, vít me X, động cơ X."""
    motion = cfg["motion"]
    travel_x = float(motion["travel"]["x_mm"])
    support_height = float(cfg["frame"]["rail_support_height_mm"])
    carriage_height = CARRIAGE_SIZES["HGH15CA"][1]
    beam_bottom = support_height + carriage_height
    beam_center = beam_bottom + 20.0
    nodes: list[PartNode] = []

    for side in (-1.0, 1.0):
        carriage = _carriage_mesh("HGH15CA", detailed=detailed)
        carriage.apply_translation([side * travel_x / 2.0, 0.0, support_height + carriage_height])
        nodes.append(PartNode(f"y_carriage_{'l' if side < 0 else 'r'}", carriage, "steel_black_oxide"))

    beam = primitives.beveled_box((travel_x + 100.0, 40.0, 40.0), bevel=1.0)
    beam.apply_translation([0.0, 0.0, beam_center])
    nodes.append(PartNode("beam_x", beam, "aluminum_anodized"))

    for side in (-1.0, 1.0):
        plate = primitives.beveled_box((10.0, 60.0, 60.0), bevel=0.8)
        plate.apply_translation([side * (travel_x / 2.0 + 50.0), 0.0, beam_center])
        nodes.append(PartNode(f"end_plate_{'l' if side < 0 else 'r'}", plate, "aluminum_anodized"))

    for index, z_offset in enumerate((10.0, 30.0), start=1):
        rail = _rail_mesh("MGN15", travel_x, detailed=detailed)
        rail.apply_translation([-travel_x / 2.0, -20.0, beam_bottom + z_offset])
        nodes.append(PartNode(f"x_rail_{index}", rail, "steel_ground"))

    screw = _shaft_mesh(travel_x, detailed=detailed)
    screw.apply_translation([-travel_x / 2.0, -15.0, beam_bottom + 20.0])
    nodes.append(PartNode("x_screw", screw, "steel_ground"))

    bk = _support_mesh("BK12", detailed=detailed)
    for part in bk:
        mesh = part.mesh.copy()
        mesh.apply_translation([-travel_x / 2.0 - 25.0, -15.0, beam_bottom + 20.0])
        nodes.append(PartNode(f"x_support_bk_{part.node}", mesh, part.material))
    bf = _support_mesh("BF12", detailed=detailed)
    for part in bf:
        mesh = part.mesh.copy()
        mesh.apply_translation([travel_x / 2.0, -15.0, beam_bottom + 20.0])
        nodes.append(PartNode(f"x_support_bf_{part.node}", mesh, part.material))

    motor_nodes = motors._closed_loop_motor(
        cfg,
        "NEMA23",
        float(motion["motors"]["body_mm"]),
        float(motion["motors"]["encoder_mm"]),
        float(motion["motors"]["shaft_mm"]),
        detailed=detailed,
    )
    for part in motor_nodes:
        mesh = part.mesh.copy()
        mesh.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2.0, [0.0, 1.0, 0.0]))
        mesh.apply_translation([-travel_x / 2.0 - 25.0, -15.0, beam_bottom + 20.0])
        nodes.append(PartNode(f"x_motor_{part.node}", mesh, part.material))

    nut_nodes = _nut_mesh(detailed=detailed)
    for part in nut_nodes:
        mesh = part.mesh.copy()
        mesh.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 2.0, [0.0, 1.0, 0.0]))
        mesh.apply_translation([0.0, 0.0, support_height + carriage_height / 2.0])
        nodes.append(PartNode(f"y_nut_{part.node}", mesh, part.material))
    return nodes


def build_gantry_y(cfg: dict[str, Any]) -> ModelSpec:
    """Cụm gantry chạy theo Y, dựng ở vị trí home trong tọa độ máy."""
    standard = _gantry_nodes(cfg, detailed=False)
    hd = _gantry_nodes(cfg, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    motion = cfg["motion"]
    support_height = float(cfg["frame"]["rail_support_height_mm"])
    carriage_height = CARRIAGE_SIZES["HGH15CA"][1]
    return ModelSpec(
        id="motion/gantry_y",
        ten="Cụm gantry Y",
        dot="G2",
        nhom="motion",
        kieu_goc="may_home",
        goc="Gốc vùng làm việc trên mặt tấm đế, Y = 0",
        truc="Chạy theo +Y",
        chuyen_dong="Y",
        simlab_node="gantry_y",
        anchors={
            "y_nut_axis": {"pos": [0.0, 0.0, support_height + carriage_height / 2.0], "dir": [0.0, 1.0, 0.0]},
            "x_screw_axis": {
                "pos": [0.0, -15.0, support_height + carriage_height + 20.0],
                "dir": [1.0, 0.0, 0.0],
            },
            "x_rail_top": {
                "pos": [0.0, -20.0, support_height + carriage_height + 40.0],
                "dir": [1.0, 0.0, 0.0],
            },
        },
        vat_lieu=["aluminum_anodized", "steel_ground", "steel_black_oxide", "plastic_black", "aluminum_raw"],
        extra_materials=[],
        params={
            "travel_x_mm": float(motion["travel"]["x_mm"]),
            "travel_y_mm": float(motion["travel"]["y_mm"]),
            "rail_support_height_mm": support_height,
        },
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 + catalog HIWIN/NEMA",
        assumptions=[
            "Vị trí ray X và vít me X trên dầm lấy theo mặc định, đo lại theo hàng thật",
            "Chiều cao lắp ray Y lấy từ config (110 mm)",
        ],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("dài dầm X", float(standard[2].mesh.extents[0]), float(motion["travel"]["x_mm"]) + 100.0),
        ],
    )


def _carriage_x_nodes(cfg: dict[str, Any], detailed: bool) -> list[PartNode]:
    """Tấm carriage X + con trượt X + đai ốc X ở vị trí home."""
    support_height = float(cfg["frame"]["rail_support_height_mm"])
    carriage_height = CARRIAGE_SIZES["HGH15CA"][1]
    beam_bottom = support_height + carriage_height
    plate_z = beam_bottom + 20.0
    nodes: list[PartNode] = []
    plate = primitives.beveled_box((80.0, 30.0, 10.0), bevel=0.8)
    plate.apply_translation([0.0, -35.0, plate_z])
    nodes.append(PartNode("plate", plate, "aluminum_anodized"))
    for index, z_offset in enumerate((10.0, 30.0), start=1):
        carriage = _carriage_mesh("MGN15H", detailed=detailed)
        carriage.apply_translation([0.0, -25.0, beam_bottom + z_offset])
        nodes.append(PartNode(f"x_carriage_{index}", carriage, "steel_black_oxide"))
    nut_nodes = _nut_mesh(detailed=detailed)
    for part in nut_nodes:
        mesh = part.mesh.copy()
        mesh.apply_translation([0.0, -15.0, plate_z])
        nodes.append(PartNode(f"x_nut_{part.node}", mesh, part.material))
    return nodes


def build_carriage_x(cfg: dict[str, Any]) -> ModelSpec:
    """Tấm carriage X + con trượt X + đai ốc X, dựng ở vị trí home."""
    standard = _carriage_x_nodes(cfg, detailed=False)
    hd = _carriage_x_nodes(cfg, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    support_height = float(cfg["frame"]["rail_support_height_mm"])
    carriage_height = CARRIAGE_SIZES["HGH15CA"][1]
    return ModelSpec(
        id="motion/carriage_x",
        ten="Cụm carriage X",
        dot="G2",
        nhom="motion",
        kieu_goc="may_home",
        goc="Gốc vùng làm việc trên mặt tấm đế, X = 0",
        truc="Chạy theo +X (đi cùng gantry Y)",
        chuyen_dong="X",
        simlab_node="carriage_x",
        anchors={
            "head_mount": {
                "pos": [0.0, -35.0, support_height + carriage_height + 25.0],
                "dir": [0.0, 0.0, 1.0],
            },
        },
        vat_lieu=["aluminum_anodized", "steel_black_oxide"],
        extra_materials=[],
        params={"travel_x_mm": float(cfg["motion"]["travel"]["x_mm"])},
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 + catalog HIWIN",
        assumptions=["Kích thước tấm carriage lấy theo mặc định, đo lại theo hàng thật"],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng tấm", float(standard[0].mesh.extents[0]), 80.0),
        ],
    )


def build_all(cfg: dict[str, Any]) -> list[ModelSpec]:
    """Toàn bộ mô hình đợt G2."""
    motion = cfg["motion"]
    travel_x = float(motion["travel"]["x_mm"])
    travel_y = float(motion["travel"]["y_mm"])
    z_travel = float(motion["travel"]["z_mm"])
    specs = [
        build_gantry_y(cfg),
        build_carriage_x(cfg),
        build_ballscrew_shaft(cfg, travel_x),
        build_ballscrew_shaft(cfg, travel_y),
        build_ballscrew_nut(cfg),
        build_support(cfg, "BK12"),
        build_support(cfg, "BF12"),
        build_coupling(cfg),
        build_endstop(cfg),
        motors.build_motor_nema17_cl(cfg),
        motors.build_motor_nema23_cl(cfg),
    ]
    for model, length in (
        ("HGR15", travel_y),
        ("MGN15", travel_x),
        ("MGN7", z_travel),
    ):
        specs.append(build_rail(cfg, model, length))
    for model in ("HGH15CA", "MGN15H", "MGN7H"):
        specs.append(build_carriage(cfg, model))
    return specs
