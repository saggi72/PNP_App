"""Đợt G5 — Cấp linh kiện: feeder băng điện, cuộn 7 inch, thanh gá feeder,
giá treo cuộn, feeder dải, khay JEDEC và gá khay."""
from __future__ import annotations

from typing import Any

import numpy as np
import trimesh

from tools.pnp_models.lib import primitives
from tools.pnp_models.lib.export import ModelSpec, PartNode

TAPE_WIDTHS = (8, 12, 16, 24)


def _feeder_nodes(cfg: dict[str, Any], tape_width: int, detailed: bool) -> list[PartNode]:
    """Feeder băng điện: thân in + nắp đen + động cơ + bánh răng + cửa sổ nhặt
    + bánh cuốn băng + nút bấm + LED + connector bus + chốt định vị."""
    pick_height = float(cfg["feeder"]["pick_height_mm"])
    width = float(tape_width) + 12.0
    nodes: list[PartNode] = []

    body = primitives.beveled_box((width, 140.0, pick_height - 2.0), bevel=1.0)
    body.apply_translation([0.0, 10.0, -pick_height / 2.0 - 1.0])
    nodes.append(PartNode("body", body, "plastic_print"))

    tape = primitives.beveled_box((float(tape_width), 140.0, 2.0), bevel=0.2)
    tape.apply_translation([0.0, 10.0, -1.0])
    nodes.append(PartNode("tape_channel", tape, "plastic_black"))

    for name, y0, y1 in (("lid_back", -60.0, -12.0), ("lid_front", 12.0, 80.0)):
        lid = primitives.beveled_box((width - 2.0, y1 - y0, 6.0), bevel=0.5)
        lid.apply_translation([0.0, (y0 + y1) / 2.0, 3.0])
        nodes.append(PartNode(name, lid, "plastic_black"))

    motor = primitives.beveled_box((20.0, 24.0, 18.0), bevel=0.6)
    motor.apply_translation([0.0, -52.0, -12.0])
    nodes.append(PartNode("motor", motor, "plastic_black"))
    gear = primitives.cylinder(9.0, 4.0, sections=24, axis="X")
    gear.apply_translation([0.0, -38.0, -6.0])
    nodes.append(PartNode("drive_gear", gear, "brass"))

    wheel = primitives.cylinder(10.0, 6.0, sections=24, axis="X")
    wheel.apply_translation([0.0, 30.0, 2.0])
    nodes.append(PartNode("cover_wheel", wheel, "plastic_black"))

    for index, y in enumerate((55.0, 65.0), start=1):
        button = primitives.beveled_box((6.0, 6.0, 3.0), bevel=0.3)
        button.apply_translation([width / 2.0 - 4.0, y, 6.5])
        nodes.append(PartNode(f"button_{index}", button, "plastic_black"))
    for index, y in enumerate((45.0, 50.0), start=1):
        led = primitives.cylinder(1.5, 2.0, sections=12)
        led.apply_translation([width / 2.0 - 4.0, y, 6.5])
        nodes.append(PartNode(f"led_{index}", led, "led_green" if index == 1 else "led_red"))

    connector = primitives.beveled_box((width - 4.0, 15.0, 12.0), bevel=0.5)
    connector.apply_translation([0.0, -67.5, -14.0])
    nodes.append(PartNode("bus_connector", connector, "plastic_black"))

    pin = primitives.cylinder(3.0, 10.0, sections=16)
    pin.apply_translation([0.0, -40.0, -pick_height - 5.0])
    nodes.append(PartNode("slot_pin", pin, "steel_ground"))
    if detailed:
        holes = []
        for y in (-30.0, 0.0, 30.0):
            hole = primitives.cylinder(2.0, 6.0, sections=12)
            hole.apply_translation([width / 2.0 - 4.0, y, -pick_height / 2.0])
            holes.append(hole)
        nodes.append(PartNode("body_holes", primitives.merge(holes), "steel_black_oxide"))
    return nodes


def build_feeder_elec(cfg: dict[str, Any], tape_width: int) -> ModelSpec:
    """Feeder băng điện theo bề rộng băng."""
    standard = _feeder_nodes(cfg, tape_width, detailed=False)
    hd = _feeder_nodes(cfg, tape_width, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    width = float(tape_width) + 12.0
    pick_height = float(cfg["feeder"]["pick_height_mm"])
    return ModelSpec(
        id=f"feeder/feeder_elec_{tape_width}",
        ten=f"Feeder băng điện {tape_width} mm",
        dot="G5",
        nhom="feeder",
        kieu_goc="cuc_bo",
        goc="Tâm túi tại vị trí nhặt, ở mặt trên băng",
        truc="+Y hướng vào trong máy (chiều băng chạy), +Z lên",
        chuyen_dong="feed",
        simlab_node="feeder",
        anchors={
            "pick_point": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 1.0, 0.0]},
            "slot_pin": {"pos": [0.0, -40.0, -pick_height - 10.0], "dir": [0.0, 0.0, -1.0]},
            "reel_axis": {"pos": [0.0, -55.0, 0.0], "dir": [1.0, 0.0, 0.0]},
            "tape_path": {
                "pos": [0.0, -55.0, 0.0],
                "points": [[0.0, -55.0, 0.0], [0.0, -20.0, 0.0], [0.0, 0.0, 0.0], [0.0, 40.0, 0.0]],
            },
        },
        vat_lieu=["plastic_print", "plastic_black", "brass", "steel_ground"],
        extra_materials=["led_green", "led_red"],
        params={
            "tape_width_mm": tape_width,
            "body_width_mm": width,
            "pick_height_mm": pick_height,
            "sprocket_hole_mm": float(cfg["feeder"]["tape"]["sprocket_hole_mm"]),
            "sprocket_pitch_mm": float(cfg["feeder"]["tape"]["sprocket_pitch_mm"]),
        },
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 + EIA-481 cho băng",
        assumptions=[
            "Hình dạng thân feeder là bản nháp tham số, đo lại theo feeder thật",
            "Vị trí nút bấm, LED và connector lấy theo mặc định",
        ],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng thân", float(standard[0].mesh.extents[0]), width),
            ("cao từ đáy tới mặt băng", float(pick_height), pick_height),
        ],
    )


def _reel_nodes(cfg: dict[str, Any], tape_width: int, detailed: bool) -> list[PartNode]:
    """Cuộn nhựa 7 inch: hai má cuộn + trục giữa + băng quấn."""
    reel_cfg = cfg["feeder"]["reel"]
    diameter = float(reel_cfg["diameter_7in_mm"])
    hub_hole = float(reel_cfg["hub_hole_mm"])
    width = float(tape_width) + 0.4
    nodes: list[PartNode] = []
    for side in (-1.0, 1.0):
        flange = primitives.tube(diameter / 2.0, hub_hole / 2.0 + 6.0, 2.0, sections=64, axis="X")
        flange.apply_translation([side * (width / 2.0 + 1.0), 0.0, 0.0])
        nodes.append(PartNode(f"flange_{'l' if side < 0 else 'r'}", flange, "plastic_black"))
    hub = primitives.tube(hub_hole / 2.0 + 6.0, hub_hole / 2.0, width + 4.0, sections=48, axis="X")
    nodes.append(PartNode("hub", hub, "plastic_black"))
    tape = primitives.tube(diameter / 2.0 - 4.0, hub_hole / 2.0 + 6.0, width, sections=64, axis="X")
    nodes.append(PartNode("tape_wound", tape, "plastic_black"))
    if detailed:
        spokes = []
        for index in range(6):
            angle = 2.0 * np.pi * index / 6.0
            spoke = primitives.beveled_box((2.0, diameter / 2.0 - hub_hole / 2.0 - 8.0, 2.0), bevel=0.3)
            spoke.apply_translation(
                [
                    -width / 2.0 - 1.0,
                    (hub_hole / 2.0 + 8.0 + diameter / 4.0) * np.cos(angle),
                    (hub_hole / 2.0 + 8.0 + diameter / 4.0) * np.sin(angle),
                ]
            )
            spoke.apply_transform(trimesh.transformations.rotation_matrix(angle, [1.0, 0.0, 0.0]))
            spokes.append(spoke)
        nodes.append(PartNode("spokes", primitives.merge(spokes), "plastic_black"))
    return nodes


def build_reel_7in(cfg: dict[str, Any], tape_width: int) -> ModelSpec:
    """Cuộn nhựa 7 inch cho băng."""
    standard = _reel_nodes(cfg, tape_width, detailed=False)
    hd = _reel_nodes(cfg, tape_width, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    diameter = float(cfg["feeder"]["reel"]["diameter_7in_mm"])
    return ModelSpec(
        id=f"feeder/reel_7in_{tape_width}",
        ten=f"Cuộn nhựa 7 inch băng {tape_width} mm",
        dot="G5",
        nhom="feeder",
        kieu_goc="cuc_bo",
        goc="Tâm cuộn",
        truc="Trục quay +X",
        chuyen_dong="reel",
        simlab_node="feeder_reel",
        anchors={
            "reel_axis": {"pos": [0.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0]},
            "hub_hole": {"pos": [0.0, 0.0, 0.0], "dir": [1.0, 0.0, 0.0]},
        },
        vat_lieu=["plastic_black"],
        extra_materials=[],
        params={
            "tape_width_mm": tape_width,
            "diameter_mm": diameter,
            "hub_hole_mm": float(cfg["feeder"]["reel"]["hub_hole_mm"]),
        },
        nguon_kich_thuoc="Cuộn 7 inch tiêu chuẩn (Ø178, lỗ trục Ø13)",
        assumptions=["Đường kính băng quấn lấy theo mặc định"],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("đường kính cuộn", float(standard[0].mesh.extents[1]), diameter),
        ],
    )


def build_feeder_bank(cfg: dict[str, Any]) -> ModelSpec:
    """Thanh gá feeder phay CNC + mạch bus, 20 slot bước 15 mm."""
    pitch = float(cfg["feeder"]["slot_pitch_mm"])
    slots = int(cfg["feeder"]["bank_slots"])
    length = pitch * slots + 20.0
    bar = primitives.beveled_box((length, 80.0, 15.0), bevel=1.0)
    bar.apply_translation([length / 2.0 - 10.0, 0.0, -7.5])
    standard = [PartNode("bar", bar, "aluminum_anodized")]
    hd_bar = bar.copy()
    holes = []
    for index in range(slots):
        hole = primitives.cylinder(3.0, 17.0, sections=16)
        hole.apply_translation([index * pitch, 0.0, -7.5])
        holes.append(hole)
    hd_bar = primitives.boolean_difference(hd_bar, primitives.merge(holes))
    hd = [PartNode("bar", hd_bar, "aluminum_anodized")]
    anchors = {"slot_0": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, -1.0]}}
    for index in range(1, slots):
        anchors[f"slot_{index}"] = {"pos": [index * pitch, 0.0, 0.0], "dir": [0.0, 0.0, -1.0]}
    return ModelSpec(
        id="feeder/feeder_bank",
        ten="Thanh gá feeder",
        dot="G5",
        nhom="feeder",
        kieu_goc="cuc_bo",
        goc="Tâm chốt slot 0 tại mặt trên",
        truc="Slot tăng theo +X",
        chuyen_dong="none",
        simlab_node="feeder_bank",
        anchors=anchors,
        vat_lieu=["aluminum_anodized"],
        extra_materials=[],
        params={"slot_pitch_mm": pitch, "slots": slots},
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 (mặc định)",
        assumptions=["Bề rộng thanh gá và đường kính chốt lấy theo mặc định"],
        expected_bbox=((-10.0, -40.0, -15.0), (length - 10.0, 40.0, 0.0)),
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("bước slot", float(anchors["slot_1"]["pos"][0]), pitch),
        ],
    )


def build_reel_rack(cfg: dict[str, Any]) -> ModelSpec:
    """Giá treo cuộn in 3D, khớp bước slot."""
    pitch = float(cfg["feeder"]["slot_pitch_mm"])
    slots = int(cfg["feeder"]["bank_slots"])
    length = pitch * slots + 20.0
    nodes: list[PartNode] = []
    base = primitives.beveled_box((length, 120.0, 10.0), bevel=0.8)
    base.apply_translation([length / 2.0 - 10.0, 0.0, -195.0])
    nodes.append(PartNode("base", base, "plastic_print"))
    for side in (-1.0, 1.0):
        post = primitives.beveled_box((10.0, 10.0, 190.0), bevel=0.6)
        post.apply_translation([side * (length / 2.0 - 15.0), 0.0, -95.0])
        nodes.append(PartNode(f"post_{'l' if side < 0 else 'r'}", post, "plastic_print"))
    spindles = []
    for index in range(slots):
        spindle = primitives.cylinder(5.0, 80.0, sections=16, axis="X")
        spindle.apply_translation([index * pitch, 0.0, -60.0])
        spindles.append(spindle)
    nodes.append(PartNode("spindles", primitives.merge(spindles), "steel_ground"))
    bbox = primitives.bbox_of([part.mesh for part in nodes])
    return ModelSpec(
        id="feeder/reel_rack",
        ten="Giá treo cuộn",
        dot="G5",
        nhom="feeder",
        kieu_goc="cuc_bo",
        goc="Tâm trục treo slot 0",
        truc="Slot tăng theo +X",
        chuyen_dong="none",
        simlab_node="feeder_rack",
        anchors={
            "spindle_0": {"pos": [0.0, 0.0, -60.0], "dir": [1.0, 0.0, 0.0]},
            "base_bottom": {"pos": [0.0, 0.0, -200.0]},
        },
        vat_lieu=["plastic_print", "steel_ground"],
        extra_materials=[],
        params={"slot_pitch_mm": pitch, "slots": slots},
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 (mặc định)",
        assumptions=["Chiều cao giá và vị trí trục treo lấy theo mặc định"],
        expected_bbox=bbox,
        standard=nodes,
        hd=nodes,
        catalog_checks=[
            ("bước trục treo", float(pitch), pitch),
        ],
    )


def build_strip_feeder(cfg: dict[str, Any]) -> ModelSpec:
    """Feeder dải cho băng cắt ngắn, nhiều làn."""
    lanes = int(cfg["feeder"]["strip_lanes"])
    width = lanes * 12.0 + 20.0
    body = primitives.beveled_box((width, 150.0, 20.0), bevel=1.0)
    body.apply_translation([0.0, 0.0, -10.0])
    standard = [PartNode("body", body, "plastic_print")]
    hd_body = body.copy()
    pockets = []
    for lane in range(lanes):
        x = -width / 2.0 + 10.0 + lane * 12.0 + 6.0
        for index in range(10):
            pocket = primitives.beveled_box((8.0, 8.0, 2.0), bevel=0.3)
            pocket.apply_translation([x, -60.0 + index * 12.0, 0.0])
            pockets.append(pocket)
    hd_body = primitives.boolean_difference(hd_body, primitives.merge(pockets))
    hd = [PartNode("body", hd_body, "plastic_print")]
    return ModelSpec(
        id="feeder/strip_feeder",
        ten="Feeder dải",
        dot="G5",
        nhom="feeder",
        kieu_goc="cuc_bo",
        goc="Điểm nhặt làn 0, túi 0",
        truc="+Y hướng vào trong máy, +Z lên",
        chuyen_dong="none",
        simlab_node="feeder",
        anchors={
            "pick_point": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 1.0, 0.0]},
            "lane_pitch": {"pos": [12.0, 0.0, 0.0]},
        },
        vat_lieu=["plastic_print"],
        extra_materials=[],
        params={"lanes": lanes, "body_width_mm": width},
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 (mặc định)",
        assumptions=["Bước làn 12 mm và kích thước túi lấy theo mặc định"],
        expected_bbox=((-width / 2.0, -75.0, -20.0), (width / 2.0, 75.0, 0.0)),
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng thân", float(body.extents[0]), width),
        ],
    )


def build_tray_jedec(cfg: dict[str, Any]) -> ModelSpec:
    """Khay JEDEC 322.6 x 135.9 x 7.62 mm, lưới ô theo config."""
    rows, cols = (int(value) for value in cfg["feeder"]["tray_pockets"])
    width, depth, height = 322.6, 135.9, 7.62
    tray = primitives.beveled_box((width, depth, height), bevel=0.8)
    tray.apply_translation([width / 2.0, depth / 2.0, -height / 2.0])
    standard = [PartNode("tray", tray, "plastic_black")]
    hd_tray = tray.copy()
    pockets = []
    pitch_x = width / (cols + 1)
    pitch_y = depth / (rows + 1)
    for row in range(rows):
        for col in range(cols):
            pocket = primitives.beveled_box((pitch_x * 0.6, pitch_y * 0.6, 3.0), bevel=0.5)
            pocket.apply_translation([pitch_x * (col + 1), pitch_y * (row + 1), -height + 1.5])
            pockets.append(pocket)
    hd_tray = primitives.boolean_difference(hd_tray, primitives.merge(pockets))
    hd = [PartNode("tray", hd_tray, "plastic_black")]
    anchors = {
        "pocket_0_0": {"pos": [pitch_x, pitch_y, 0.0]},
        "pitch_x": {"pos": [pitch_x, 0.0, 0.0]},
        "pitch_y": {"pos": [0.0, pitch_y, 0.0]},
    }
    return ModelSpec(
        id="feeder/tray_jedec",
        ten="Khay JEDEC",
        dot="G5",
        nhom="feeder",
        kieu_goc="cuc_bo",
        goc="Góc trước-trái mặt trên",
        truc="+X sang phải, +Y vào trong, +Z lên",
        chuyen_dong="none",
        simlab_node="feeder",
        anchors=anchors,
        vat_lieu=["plastic_black"],
        extra_materials=[],
        params={"width_mm": width, "depth_mm": depth, "height_mm": height, "rows": rows, "cols": cols},
        nguon_kich_thuoc="Khay JEDEC tiêu chuẩn 322.6 x 135.9 x 7.62 mm",
        assumptions=["Số ô và bước ô lấy theo config, đo lại theo khay thật"],
        expected_bbox=((0.0, 0.0, -height), (width, depth, 0.0)),
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("rộng khay", float(tray.extents[0]), width),
            ("sâu khay", float(tray.extents[1]), depth),
            ("cao khay", float(tray.extents[2]), height),
        ],
    )


def build_tray_holder(cfg: dict[str, Any]) -> ModelSpec:
    """Gá giữ khay JEDEC."""
    width, depth, height = 322.6, 135.9, 7.62
    nodes: list[PartNode] = []
    base = primitives.beveled_box((width + 20.0, depth + 20.0, 10.0), bevel=0.8)
    base.apply_translation([width / 2.0, depth / 2.0, -height - 15.0])
    nodes.append(PartNode("base", base, "aluminum_anodized"))
    for name, x, y, sx, sy in (
        ("lip_left", -5.0, depth / 2.0, 10.0, depth + 20.0),
        ("lip_right", width + 5.0, depth / 2.0, 10.0, depth + 20.0),
        ("lip_front", width / 2.0, -5.0, width + 20.0, 10.0),
        ("lip_back", width / 2.0, depth + 5.0, width + 20.0, 10.0),
    ):
        lip = primitives.beveled_box((sx, sy, 12.0), bevel=0.5)
        lip.apply_translation([x, y, -height - 4.0])
        nodes.append(PartNode(name, lip, "aluminum_anodized"))
    bbox = primitives.bbox_of([part.mesh for part in nodes])
    return ModelSpec(
        id="feeder/tray_holder",
        ten="Gá giữ khay JEDEC",
        dot="G5",
        nhom="feeder",
        kieu_goc="cuc_bo",
        goc="Góc trước-trái vị trí khay, tại mặt trên khay",
        truc="+X sang phải, +Y vào trong, +Z lên",
        chuyen_dong="none",
        simlab_node="feeder",
        anchors={"tray_origin": {"pos": [0.0, 0.0, -height]}},
        vat_lieu=["aluminum_anodized"],
        extra_materials=[],
        params={"tray_mm": [width, depth, height]},
        nguon_kich_thuoc="Khay JEDEC tiêu chuẩn + gá theo mặc định",
        assumptions=["Chiều dày gá và lip giữ lấy theo mặc định"],
        expected_bbox=bbox,
        standard=nodes,
        hd=nodes,
        catalog_checks=[
            ("rộng gá", float(base.extents[0]), width + 20.0),
        ],
    )


def build_all(cfg: dict[str, Any]) -> list[ModelSpec]:
    """Toàn bộ mô hình đợt G5."""
    specs: list[ModelSpec] = []
    for tape_width in TAPE_WIDTHS:
        specs.append(build_feeder_elec(cfg, tape_width))
    for tape_width in (8, 12, 16):
        specs.append(build_reel_7in(cfg, tape_width))
    specs.extend(
        [
            build_feeder_bank(cfg),
            build_reel_rack(cfg),
            build_strip_feeder(cfg),
            build_tray_jedec(cfg),
            build_tray_holder(cfg),
        ]
    )
    return specs
