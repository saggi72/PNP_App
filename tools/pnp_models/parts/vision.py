"""Đợt G4 — Thị giác: camera trên, camera dưới và gá chỉnh camera."""
from __future__ import annotations

from typing import Any

import numpy as np

from tools.pnp_models.lib import primitives
from tools.pnp_models.lib.export import ModelSpec, PartNode


def _ring_light(diameter: float, height: float, detailed: bool) -> list[PartNode]:
    """Đèn vòng LED: thân vòng + tấm khuếch tán (Chi tiết: từng LED)."""
    outer = diameter / 2.0
    ring = primitives.tube(outer, outer - 8.0, height, sections=48)
    nodes = [PartNode("ring_body", ring, "aluminum_anodized")]
    diffuser = primitives.tube(outer - 1.0, outer - 7.0, height * 0.4, sections=48)
    diffuser.apply_translation([0.0, 0.0, -height * 0.3])
    nodes.append(PartNode("diffuser", diffuser, "glass_clear"))
    if detailed:
        leds = []
        count = 12
        for index in range(count):
            angle = 2.0 * np.pi * index / count
            led = primitives.cylinder(1.2, 1.0, sections=12)
            led.apply_translation([(outer - 4.0) * np.cos(angle), (outer - 4.0) * np.sin(angle), -height * 0.5])
            leds.append(led)
        nodes.append(PartNode("leds", primitives.merge(leds), "led_white"))
    return nodes


def _cam_top_nodes(cfg: dict[str, Any], detailed: bool) -> list[PartNode]:
    """Camera trên: bo mạch + ống kính M12 + đèn vòng + gá, nhìn −Z."""
    vision = cfg["vision"]["cam_top"]
    board_x, board_y = (float(value) for value in vision["board_mm"])
    ring_diameter = float(vision["ring_light_diameter_mm"])
    nodes: list[PartNode] = []

    lens = primitives.tube(7.0, 5.0, 20.0, sections=32)
    lens.apply_translation([0.0, 0.0, 10.0])
    nodes.append(PartNode("lens_barrel", lens, "aluminum_anodized"))
    glass = primitives.cylinder(5.0, 1.0, sections=32)
    glass.apply_translation([0.0, 0.0, 0.5])
    nodes.append(PartNode("lens_glass", glass, "glass_clear"))

    board = primitives.beveled_box((board_x, board_y, 1.6), bevel=0.3)
    board.apply_translation([0.0, 0.0, 20.8])
    nodes.append(PartNode("board", board, "fr4_green_mask"))
    sensor = primitives.beveled_box((10.0, 10.0, 3.0), bevel=0.3)
    sensor.apply_translation([0.0, 0.0, 21.6])
    nodes.append(PartNode("sensor", sensor, "plastic_black"))

    for part in _ring_light(ring_diameter, 8.0, detailed):
        mesh = part.mesh.copy()
        mesh.apply_translation([0.0, 0.0, 4.0])
        nodes.append(PartNode(part.node, mesh, part.material))

    bracket = primitives.beveled_box((50.0, 50.0, 6.0), bevel=0.6)
    bracket.apply_translation([0.0, 0.0, 26.0])
    nodes.append(PartNode("bracket", bracket, "aluminum_anodized"))
    if detailed:
        holes = []
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                hole = primitives.cylinder(2.5, 8.0, sections=16)
                hole.apply_translation([sx * 18.0, sy * 18.0, 26.0])
                holes.append(hole)
        nodes.append(PartNode("bracket_holes", primitives.merge(holes), "steel_black_oxide"))
    return nodes


def build_cam_top(cfg: dict[str, Any]) -> ModelSpec:
    """Camera trên nhìn −Z, gốc tại tâm quang học ở mặt trước ống kính."""
    vision = cfg["vision"]["cam_top"]
    working = float(vision["working_distance_mm"])
    standard = _cam_top_nodes(cfg, detailed=False)
    hd = _cam_top_nodes(cfg, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    return ModelSpec(
        id="vision/cam_top",
        ten="Camera trên",
        dot="G4",
        nhom="vision",
        kieu_goc="cuc_bo",
        goc="Tâm quang học tại mặt trước ống kính",
        truc="Nhìn theo −Z",
        chuyen_dong="none",
        simlab_node="cam_top",
        anchors={
            "optical_center": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, -1.0]},
            "focus_point": {"pos": [0.0, 0.0, -working], "dir": [0.0, 0.0, -1.0], "virtual": True},
            "mount_face": {"pos": [0.0, 0.0, 29.0], "dir": [0.0, 0.0, 1.0]},
        },
        vat_lieu=["aluminum_anodized", "glass_clear", "fr4_green_mask", "plastic_black"],
        extra_materials=["led_white"],
        params={
            "board_mm": [float(value) for value in vision["board_mm"]],
            "ring_light_diameter_mm": float(vision["ring_light_diameter_mm"]),
            "working_distance_mm": working,
        },
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 (mặc định)",
        assumptions=[
            "Kích thước bo camera 38 x 38 mm và đèn vòng Ø60 lấy theo mặc định",
            "focus_point là anchor ảo nằm ngoài mô hình theo khoảng làm việc",
        ],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("đường kính đèn vòng", float(standard[4].mesh.extents[0]), float(vision["ring_light_diameter_mm"])),
        ],
    )


def _cam_bottom_nodes(cfg: dict[str, Any], detailed: bool) -> list[PartNode]:
    """Camera dưới: kính chắn + đèn vòng lớn + camera nhìn +Z + gá chỉnh."""
    vision = cfg["vision"]["cam_bottom"]
    ring_diameter = float(vision["ring_light_diameter_mm"])
    glass_thickness = float(vision["glass_thickness_mm"])
    nodes: list[PartNode] = []

    glass = primitives.cylinder(ring_diameter / 2.0, glass_thickness, sections=48)
    glass.apply_translation([0.0, 0.0, -glass_thickness / 2.0])
    nodes.append(PartNode("glass", glass, "glass_clear"))

    for part in _ring_light(ring_diameter, 10.0, detailed):
        mesh = part.mesh.copy()
        mesh.apply_translation([0.0, 0.0, -glass_thickness - 5.0])
        nodes.append(PartNode(part.node, mesh, part.material))

    lens = primitives.tube(7.0, 5.0, 20.0, sections=32)
    lens.apply_translation([0.0, 0.0, -glass_thickness - 25.0])
    nodes.append(PartNode("lens_barrel", lens, "aluminum_anodized"))
    board = primitives.beveled_box((38.0, 38.0, 1.6), bevel=0.3)
    board.apply_translation([0.0, 0.0, -glass_thickness - 35.8])
    nodes.append(PartNode("board", board, "fr4_green_mask"))

    bracket = primitives.beveled_box((60.0, 60.0, 6.0), bevel=0.6)
    bracket.apply_translation([0.0, 0.0, -glass_thickness - 40.0])
    nodes.append(PartNode("bracket", bracket, "aluminum_anodized"))
    if detailed:
        holes = []
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                hole = primitives.cylinder(2.5, 8.0, sections=16)
                hole.apply_translation([sx * 22.0, sy * 22.0, -glass_thickness - 40.0])
                holes.append(hole)
        nodes.append(PartNode("bracket_holes", primitives.merge(holes), "steel_black_oxide"))
    return nodes


def build_cam_bottom(cfg: dict[str, Any]) -> ModelSpec:
    """Camera dưới nhìn +Z, gốc tại tâm mặt trên kính chắn."""
    vision = cfg["vision"]["cam_bottom"]
    working = float(vision["working_distance_mm"])
    standard = _cam_bottom_nodes(cfg, detailed=False)
    hd = _cam_bottom_nodes(cfg, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    return ModelSpec(
        id="vision/cam_bottom",
        ten="Camera dưới",
        dot="G4",
        nhom="vision",
        kieu_goc="cuc_bo",
        goc="Tâm mặt trên kính chắn",
        truc="Nhìn theo +Z",
        chuyen_dong="none",
        simlab_node="cam_bottom",
        anchors={
            "optical_center": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, 1.0]},
            "focus_point": {"pos": [0.0, 0.0, working], "dir": [0.0, 0.0, 1.0], "virtual": True},
        },
        vat_lieu=["glass_clear", "aluminum_anodized", "fr4_green_mask"],
        extra_materials=["led_white"],
        params={
            "ring_light_diameter_mm": float(vision["ring_light_diameter_mm"]),
            "glass_thickness_mm": float(vision["glass_thickness_mm"]),
            "working_distance_mm": working,
        },
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 (mặc định)",
        assumptions=[
            "Đèn vòng Ø90 và kính chắn dày 3 mm lấy theo mặc định",
            "focus_point là anchor ảo nằm ngoài mô hình theo khoảng làm việc",
        ],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("đường kính kính chắn", float(standard[0].mesh.extents[0]), float(vision["ring_light_diameter_mm"])),
        ],
    )


def build_cam_bracket(cfg: dict[str, Any]) -> ModelSpec:
    """Gá chỉnh nghiêng bằng 2 vít tinh chỉnh."""
    plate = primitives.beveled_box((60.0, 60.0, 6.0), bevel=0.6)
    plate.apply_translation([0.0, 0.0, 3.0])
    tower = primitives.beveled_box((20.0, 60.0, 24.0), bevel=0.8)
    tower.apply_translation([0.0, 0.0, 18.0])
    body = primitives.boolean_union([plate, tower])
    standard = [PartNode("body", body, "aluminum_anodized")]
    hd_body = body.copy()
    screws = []
    for sy in (-1.0, 1.0):
        screw = primitives.cylinder(2.5, 10.0, sections=16, axis="X")
        screw.apply_translation([10.0, sy * 20.0, 20.0])
        screws.append(screw)
    hd_body = primitives.boolean_union([hd_body, primitives.merge(screws)])
    hd = [PartNode("body", hd_body, "aluminum_anodized")]
    return ModelSpec(
        id="vision/cam_bracket_adjustable",
        ten="Gá chỉnh camera",
        dot="G4",
        nhom="vision",
        kieu_goc="cuc_bo",
        goc="Tâm mặt lắp camera",
        truc="Mặt lắp hướng +Z",
        chuyen_dong="none",
        simlab_node="vision",
        anchors={"camera_mount": {"pos": [0.0, 0.0, 30.0], "dir": [0.0, 0.0, 1.0]}},
        vat_lieu=["aluminum_anodized"],
        extra_materials=[],
        params={"plate_mm": [60.0, 60.0, 6.0], "tower_height_mm": 24.0},
        nguon_kich_thuoc="Gá chỉnh camera phổ biến (mặc định)",
        assumptions=["Kích thước gá và vị trí vít tinh chỉnh lấy theo mặc định"],
        expected_bbox=((-30.0, -30.0, 0.0), (30.0, 30.0, 30.0)),
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng gá", float(plate.extents[0]), 60.0),
        ],
    )


def build_all(cfg: dict[str, Any]) -> list[ModelSpec]:
    """Toàn bộ mô hình đợt G4."""
    return [
        build_cam_top(cfg),
        build_cam_bottom(cfg),
        build_cam_bracket(cfg),
    ]
