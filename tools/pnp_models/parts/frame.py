"""Đợt G1 — Khung: thanh nhôm định hình, tấm đế, cụm khung, chân chỉnh, ke góc."""
from __future__ import annotations

from typing import Any

import numpy as np
import trimesh
from shapely import affinity
from shapely.geometry import Polygon

from tools.pnp_models.lib import primitives
from tools.pnp_models.lib.export import ModelSpec, PartNode

# Tiết diện nhôm định hình: (cạnh, rộng miệng rãnh, sâu rãnh, rộng lòng rãnh, sâu lòng, lỗ tâm)
PROFILE_SECTIONS = {
    "2020": (20.0, 6.0, 8.0, 12.0, 4.0, 4.2),
    "2040": (40.0, 8.0, 10.0, 16.0, 5.0, 6.8),
    "4040": (40.0, 8.0, 12.0, 16.0, 6.0, 6.8),
}


def _t_slot_cutter(
    size: float, slot_open: float, slot_depth: float, channel: float, channel_depth: float
) -> Polygon:
    """Rãnh T ở cạnh +Y: miệng hẹp ở mặt ngoài, lòng rộng nằm sâu hơn."""
    opening_depth = slot_depth - channel_depth
    opening = Polygon(
        [
            (-slot_open / 2.0, size / 2.0 - opening_depth),
            (slot_open / 2.0, size / 2.0 - opening_depth),
            (slot_open / 2.0, size / 2.0),
            (-slot_open / 2.0, size / 2.0),
        ]
    )
    inner = Polygon(
        [
            (-channel / 2.0, size / 2.0 - slot_depth),
            (channel / 2.0, size / 2.0 - slot_depth),
            (channel / 2.0, size / 2.0 - opening_depth),
            (-channel / 2.0, size / 2.0 - opening_depth),
        ]
    )
    # Bo tròn góc lòng rãnh như nhôm định hình thật, để tiết diện liền mạch.
    inner = inner.buffer(1.0, join_style=1).buffer(-1.0, join_style=1)
    return opening.union(inner)


def _profile_section(profile: str, detailed: bool) -> Polygon:
    """Tiết diện thanh định hình: vuông trừ 4 rãnh T (Chi tiết) hoặc 4 rãnh chữ nhật."""
    size, slot_open, slot_depth, channel, channel_depth, _hole = PROFILE_SECTIONS[profile]
    section = Polygon(
        [(-size / 2.0, -size / 2.0), (size / 2.0, -size / 2.0), (size / 2.0, size / 2.0), (-size / 2.0, size / 2.0)]
    )
    for turn in range(4):
        if detailed:
            cutter = _t_slot_cutter(size, slot_open, slot_depth, channel, channel_depth)
        else:
            cutter = Polygon(
                [
                    (-slot_open / 2.0, size / 2.0 - slot_depth),
                    (slot_open / 2.0, size / 2.0 - slot_depth),
                    (slot_open / 2.0, size / 2.0),
                    (-slot_open / 2.0, size / 2.0),
                ]
            )
        if turn:
            cutter = affinity.rotate(cutter, turn * 90.0, origin=(0.0, 0.0))
        section = section.difference(cutter)
    return section


def _extrude_along_x(polygon: Polygon, length: float) -> trimesh.Trimesh:
    """Đùn tiết diện theo trục X: x 0..length, tiết diện quanh gốc YZ."""
    mesh = trimesh.creation.extrude_polygon(polygon, height=length)
    mesh.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2.0, [0.0, 1.0, 0.0]))
    return mesh


def _profile_mesh(profile: str, length: float, detailed: bool) -> trimesh.Trimesh:
    """Thanh định hình dài length, gốc tại tâm tiết diện ở đầu thanh."""
    mesh = _extrude_along_x(_profile_section(profile, detailed), length)
    if detailed:
        hole_radius = PROFILE_SECTIONS[profile][5] / 2.0
        hole = primitives.cylinder(hole_radius, length + 2.0, sections=24, axis="X")
        hole.apply_translation([length / 2.0, 0.0, 0.0])
        mesh = primitives.boolean_difference(mesh, hole)
    return mesh


def build_profile(cfg: dict[str, Any], profile: str, length: float) -> ModelSpec:
    """Một thanh nhôm định hình rời."""
    standard = _profile_mesh(profile, length, detailed=False)
    hd = _profile_mesh(profile, length, detailed=True)
    size = PROFILE_SECTIONS[profile][0]
    half = size / 2.0
    return ModelSpec(
        id=f"frame/profile_{profile}_L{int(length)}",
        ten=f"Thanh nhôm định hình {profile} dài {int(length)} mm",
        dot="G1",
        nhom="frame",
        kieu_goc="cuc_bo",
        goc="Tâm tiết diện ở đầu thanh",
        truc="Thanh chạy theo +X",
        chuyen_dong="none",
        simlab_node="frame",
        anchors={
            "start_center": {"pos": [0.0, 0.0, 0.0]},
            "end_center": {"pos": [length, 0.0, 0.0]},
        },
        vat_lieu=["aluminum_anodized"],
        extra_materials=[],
        params={"profile": profile, "length_mm": length},
        nguon_kich_thuoc="Catalog nhôm định hình phổ biến (rãnh 8 cho 4040/2040, rãnh 6 cho 2020)",
        assumptions=["Chiều dày thành và bán kính lượn góc lấy gần đúng theo catalog phổ biến"],
        expected_bbox=((0.0, -half, -half), (length, half, half)),
        standard=[PartNode("body", standard, "aluminum_anodized")],
        hd=[PartNode("body", hd, "aluminum_anodized")],
        catalog_checks=[
            ("cạnh tiết diện", float(standard.extents[1]), size),
            ("dài thanh", float(standard.extents[0]), length),
        ],
    )


def _plate_with_holes(
    width: float, depth: float, thickness: float, pitch: float, detailed: bool
) -> trimesh.Trimesh:
    """Tấm đế có lưới lỗ ren M5 và 4 lỗ chốt định vị."""
    plate = primitives.beveled_box((width, depth, thickness), bevel=1.0)
    positions = []
    count_x = int(width // pitch) - 1
    count_y = int(depth // pitch) - 1
    for ix in range(count_x):
        for iy in range(count_y):
            x = -width / 2.0 + pitch * (ix + 1)
            y = -depth / 2.0 + pitch * (iy + 1)
            positions.append((x, y, 0.0))
    plate = primitives.hole_array(plate, positions, radius=2.5, height=thickness + 2.0)
    if detailed:
        pins = [
            (-width / 2.0 + 30.0, -depth / 2.0 + 30.0, 0.0),
            (width / 2.0 - 30.0, -depth / 2.0 + 30.0, 0.0),
            (-width / 2.0 + 30.0, depth / 2.0 - 30.0, 0.0),
            (width / 2.0 - 30.0, depth / 2.0 - 30.0, 0.0),
        ]
        plate = primitives.hole_array(plate, pins, radius=3.0, height=thickness + 2.0)
    return plate


def build_base_plate(cfg: dict[str, Any]) -> ModelSpec:
    """Tấm đế riêng, gốc tại gốc vùng làm việc trên mặt tấm."""
    frame = cfg["frame"]
    plate_cfg = frame["base_plate"]
    width = float(plate_cfg["width_mm"])
    depth = float(plate_cfg["depth_mm"])
    thickness = float(plate_cfg["thickness_mm"])
    pitch = float(plate_cfg["hole_pitch_mm"])
    offset_x, offset_y = (float(value) for value in frame["work_origin_offset_mm"])
    standard = _plate_with_holes(width, depth, thickness, pitch, detailed=False)
    hd = _plate_with_holes(width, depth, thickness, pitch, detailed=True)
    for mesh in (standard, hd):
        mesh.apply_translation([width / 2.0 - offset_x, depth / 2.0 - offset_y, -thickness / 2.0])
    bbox = primitives.bbox_of([standard])
    return ModelSpec(
        id="frame/base_plate",
        ten="Tấm đế nhôm",
        dot="G1",
        nhom="frame",
        kieu_goc="may_home",
        goc="Gốc vùng làm việc trên mặt tấm đế",
        truc="Z hướng lên",
        chuyen_dong="none",
        simlab_node="frame",
        anchors={"work_origin": {"pos": [0.0, 0.0, 0.0]}},
        vat_lieu=["aluminum_anodized"],
        extra_materials=[],
        params={
            "width_mm": width,
            "depth_mm": depth,
            "thickness_mm": thickness,
            "hole_pitch_mm": pitch,
            "work_origin_offset_mm": [offset_x, offset_y],
        },
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 (mặc định)",
        assumptions=["Lưới lỗ M5 bước 50 mm là mặc định, đo lại theo hàng thật"],
        expected_bbox=bbox,
        standard=[PartNode("plate", standard, "aluminum_anodized")],
        hd=[PartNode("plate", hd, "aluminum_anodized")],
        catalog_checks=[
            ("rộng tấm", float(standard.extents[0]), width),
            ("sâu tấm", float(standard.extents[1]), depth),
            ("dày tấm", float(standard.extents[2]), thickness),
        ],
    )


def _foot_mesh(cfg: dict[str, Any], detailed: bool) -> list[PartNode]:
    """Chân chỉnh: đế cao su Ø60 + ren M12 + đai ốc."""
    feet = cfg["frame"]["feet"]
    pad_diameter = float(feet["pad_diameter_mm"])
    pad_height = float(feet["pad_height_mm"])
    thread_length = float(feet["thread_length_mm"])
    pad = primitives.cylinder(pad_diameter / 2.0, pad_height, sections=40)
    pad.apply_translation([0.0, 0.0, pad_height / 2.0])
    thread = primitives.cylinder(6.0, thread_length, sections=24)
    thread.apply_translation([0.0, 0.0, pad_height + thread_length / 2.0])
    nut = primitives.cylinder(11.0, 8.0, sections=6)
    nut.apply_translation([0.0, 0.0, pad_height + 4.0])
    nodes = [
        PartNode("pad", pad, "rubber_black"),
        PartNode("thread", thread, "steel_black_oxide"),
        PartNode("nut", nut, "steel_black_oxide"),
    ]
    if detailed:
        rings = []
        for step in range(int(thread_length // 2)):
            ring = primitives.tube(6.6, 6.0, 0.8, sections=20)
            ring.apply_translation([0.0, 0.0, pad_height + 2.0 + step * 2.0])
            rings.append(ring)
        nodes.append(PartNode("thread_rings", primitives.merge(rings), "steel_black_oxide"))
    return nodes


def build_leveling_foot(cfg: dict[str, Any]) -> ModelSpec:
    """Chân chỉnh ren M12, đế cao su Ø60."""
    feet = cfg["frame"]["feet"]
    pad_diameter = float(feet["pad_diameter_mm"])
    pad_height = float(feet["pad_height_mm"])
    thread_length = float(feet["thread_length_mm"])
    total = pad_height + thread_length
    standard = _foot_mesh(cfg, detailed=False)
    hd = _foot_mesh(cfg, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    return ModelSpec(
        id="frame/leveling_foot",
        ten="Chân chỉnh ren M12",
        dot="G1",
        nhom="frame",
        kieu_goc="cuc_bo",
        goc="Tâm mặt tiếp đất",
        truc="+Z hướng lên",
        chuyen_dong="none",
        simlab_node="frame",
        anchors={"mount_top": {"pos": [0.0, 0.0, total]}},
        vat_lieu=["rubber_black", "steel_black_oxide"],
        extra_materials=[],
        params={
            "pad_diameter_mm": pad_diameter,
            "pad_height_mm": pad_height,
            "thread_length_mm": thread_length,
        },
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 (mặc định)",
        assumptions=["Ren M12 bước 1.75, đai ốc sáu cạnh 19 mm theo tiêu chuẩn"],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("đường kính đế", float(standard[0].mesh.extents[0]), pad_diameter),
            ("tổng cao", float(bbox[1][2] - bbox[0][2]), total),
        ],
    )


def _bracket_mesh(detailed: bool) -> trimesh.Trimesh:
    """Ke góc 4040: hai chân 40 x 40 x 8, gốc tại góc trong."""
    leg_a = primitives.beveled_box((40.0, 40.0, 8.0), bevel=0.6)
    leg_a.apply_translation([20.0, 0.0, 4.0])
    leg_b = primitives.beveled_box((8.0, 40.0, 40.0), bevel=0.6)
    leg_b.apply_translation([4.0, 0.0, 20.0])
    bracket = primitives.boolean_union([leg_a, leg_b])
    if detailed:
        holes = []
        for z in (16.0, 28.0):
            hole = primitives.cylinder(3.3, 10.0, sections=20, axis="Z")
            hole.apply_translation([28.0, 0.0, z])
            holes.append(hole)
        for x in (16.0, 28.0):
            hole = primitives.cylinder(3.3, 10.0, sections=20, axis="X")
            hole.apply_translation([x, 0.0, 28.0])
            holes.append(hole)
        bracket = primitives.boolean_difference(bracket, primitives.merge(holes))
    return bracket


def build_corner_bracket(cfg: dict[str, Any]) -> ModelSpec:
    """Ke góc 4040, gốc tại góc trong."""
    standard = _bracket_mesh(detailed=False)
    hd = _bracket_mesh(detailed=True)
    bbox = primitives.bbox_of([standard])
    return ModelSpec(
        id="frame/corner_bracket_4040",
        ten="Ke góc 4040",
        dot="G1",
        nhom="frame",
        kieu_goc="cuc_bo",
        goc="Góc trong",
        truc="Hai chân theo +X và +Z",
        chuyen_dong="none",
        simlab_node="frame",
        anchors={"inner_corner": {"pos": [0.0, 0.0, 0.0]}},
        vat_lieu=["aluminum_anodized"],
        extra_materials=[],
        params={"leg_mm": 40.0, "thickness_mm": 8.0},
        nguon_kich_thuoc="Catalog ke góc nhôm định hình 4040 phổ biến",
        assumptions=["Bán kính lượn và vị trí lỗ lấy gần đúng theo catalog phổ biến"],
        expected_bbox=bbox,
        standard=[PartNode("bracket", standard, "aluminum_anodized")],
        hd=[PartNode("bracket", hd, "aluminum_anodized")],
        catalog_checks=[
            ("dài chân X", float(standard.extents[0]), 40.0),
            ("cao chân Z", float(standard.extents[2]), 40.0),
        ],
    )


def _frame_base_nodes(cfg: dict[str, Any], detailed: bool) -> list[PartNode]:
    """Cụm khung: tấm đế + 4 thanh chu vi + 4 chân, ở tọa độ máy."""
    frame = cfg["frame"]
    plate_cfg = frame["base_plate"]
    width = float(plate_cfg["width_mm"])
    depth = float(plate_cfg["depth_mm"])
    thickness = float(plate_cfg["thickness_mm"])
    pitch = float(plate_cfg["hole_pitch_mm"])
    offset_x, offset_y = (float(value) for value in frame["work_origin_offset_mm"])
    height = float(frame["frame_height_mm"])
    profile = str(frame["frame_profile"])
    size = PROFILE_SECTIONS[profile][0]
    half = size / 2.0

    plate = _plate_with_holes(width, depth, thickness, pitch, detailed=detailed)
    plate.apply_translation([width / 2.0 - offset_x, depth / 2.0 - offset_y, -thickness / 2.0])
    nodes = [PartNode("base_plate", plate, "aluminum_anodized")]

    x0 = -offset_x
    x1 = width - offset_x
    y0 = -offset_y
    y1 = depth - offset_y
    z_top = -thickness
    z_bottom = -thickness - height
    bars = {
        "profile_front": (x0, x1, y0 + half, z_top),
        "profile_back": (x0, x1, y1 - half, z_top),
        "profile_left": (y0, y1, x0 + half, z_top),
        "profile_right": (y0, y1, x1 - half, z_top),
    }
    for name, (start, end, fixed, top) in bars.items():
        length = end - start
        bar = _profile_mesh(profile, length, detailed=detailed)
        if name in ("profile_front", "profile_back"):
            bar.apply_translation([start, fixed, top - half])
        else:
            bar.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2.0, [0.0, 0.0, 1.0]))
            bar.apply_translation([fixed, start, top - half])
        nodes.append(PartNode(name, bar, "aluminum_anodized"))

    foot_nodes = _foot_mesh(cfg, detailed=detailed)
    corners = [
        (x0 + half, y0 + half),
        (x1 - half, y0 + half),
        (x0 + half, y1 - half),
        (x1 - half, y1 - half),
    ]
    for index, (cx, cy) in enumerate(corners, start=1):
        for part in foot_nodes:
            mesh = part.mesh.copy()
            mesh.apply_translation([cx, cy, z_bottom - part.mesh.bounds[1][2]])
            nodes.append(PartNode(f"foot_{index}_{part.node}", mesh, part.material))
    return nodes


def build_frame_base(cfg: dict[str, Any]) -> ModelSpec:
    """Cụm khung nhôm định hình + chân + tấm đế, gốc tại gốc vùng làm việc."""
    standard = _frame_base_nodes(cfg, detailed=False)
    hd = _frame_base_nodes(cfg, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    return ModelSpec(
        id="frame/frame_base",
        ten="Cụm khung máy",
        dot="G1",
        nhom="frame",
        kieu_goc="may_home",
        goc="Gốc vùng làm việc trên mặt tấm đế",
        truc="Z hướng lên",
        chuyen_dong="none",
        simlab_node="frame",
        anchors={
            "work_origin": {"pos": [0.0, 0.0, 0.0]},
            "plate_top": {"pos": [0.0, 0.0, 0.0]},
        },
        vat_lieu=["aluminum_anodized", "rubber_black", "steel_black_oxide"],
        extra_materials=[],
        params={
            "plate_mm": [
                float(cfg["frame"]["base_plate"]["width_mm"]),
                float(cfg["frame"]["base_plate"]["depth_mm"]),
                float(cfg["frame"]["base_plate"]["thickness_mm"]),
            ],
            "frame_height_mm": float(cfg["frame"]["frame_height_mm"]),
            "profile": str(cfg["frame"]["frame_profile"]),
        },
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 (mặc định)",
        assumptions=["Vị trí chân và thanh chu vi theo mặc định, đo lại theo hàng thật"],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng tấm đế", float(standard[0].mesh.extents[0]), float(cfg["frame"]["base_plate"]["width_mm"])),
            ("sâu tấm đế", float(standard[0].mesh.extents[1]), float(cfg["frame"]["base_plate"]["depth_mm"])),
        ],
    )


def build_all(cfg: dict[str, Any]) -> list[ModelSpec]:
    """Toàn bộ mô hình đợt G1."""
    specs = [
        build_frame_base(cfg),
        build_base_plate(cfg),
        build_leveling_foot(cfg),
        build_corner_bracket(cfg),
    ]
    profile = str(cfg["frame"]["frame_profile"])
    for length in cfg["frame"]["profile_lengths_mm"]:
        specs.append(build_profile(cfg, profile, float(length)))
    return specs
