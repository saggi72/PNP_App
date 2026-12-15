"""Đợt G6 — Phụ trợ: trạm thay nozzle, thùng phế, tấm hiệu chuẩn, hệ chân không,
nút dừng khẩn, hộp điện, vỏ máy và mắt xích dẫn cáp."""
from __future__ import annotations

from typing import Any

from tools.pnp_models.lib import primitives
from tools.pnp_models.lib.export import ModelSpec, PartNode


def _simple_spec(
    model_id: str,
    ten: str,
    nodes_standard: list[PartNode],
    nodes_hd: list[PartNode],
    params: dict[str, Any],
    anchors: dict[str, dict[str, list[float]]],
    assumptions: list[str],
    catalog_checks: list[tuple[str, float, float]],
    nguon: str = "Đặc tả bộ mô hình mục 6 (mặc định)",
) -> ModelSpec:
    """Đặc tả chung cho các bộ phận phụ trợ đơn giản."""
    bbox = primitives.bbox_of([part.mesh for part in nodes_standard])
    return ModelSpec(
        id=model_id,
        ten=ten,
        dot="G6",
        nhom="auxiliary",
        kieu_goc="cuc_bo",
        goc="Tâm mặt đáy",
        truc="+Z hướng lên",
        chuyen_dong="none",
        simlab_node="auxiliary",
        anchors=anchors,
        vat_lieu=sorted({part.material for part in nodes_standard}),
        extra_materials=[],
        params=params,
        nguon_kich_thuoc=nguon,
        assumptions=assumptions,
        expected_bbox=bbox,
        standard=nodes_standard,
        hd=nodes_hd,
        catalog_checks=catalog_checks,
    )


def build_nozzle_changer(cfg: dict[str, Any]) -> ModelSpec:
    """Trạm thay nozzle n ô, gốc tại tâm ô 0 trên mặt trên."""
    slots = int(cfg["fixture"]["nozzle_changer_slots"])
    pitch = 20.0
    length = pitch * slots + 20.0
    block = primitives.beveled_box((length, 40.0, 20.0), bevel=1.0)
    block.apply_translation([length / 2.0 - 10.0, 0.0, -10.0])
    standard = [PartNode("block", block, "aluminum_anodized")]
    hd_block = block.copy()
    holes = []
    for index in range(slots):
        hole = primitives.cylinder(6.0, 22.0, sections=24)
        hole.apply_translation([index * pitch, 0.0, -10.0])
        holes.append(hole)
    hd_block = primitives.boolean_difference(hd_block, primitives.merge(holes))
    hd = [PartNode("block", hd_block, "aluminum_anodized")]
    anchors = {"slot_0": {"pos": [0.0, 0.0, 0.0], "dir": [0.0, 0.0, -1.0]}}
    for index in range(1, slots):
        anchors[f"slot_{index}"] = {"pos": [index * pitch, 0.0, 0.0], "dir": [0.0, 0.0, -1.0]}
    return _simple_spec(
        f"auxiliary/nozzle_changer_{slots}",
        f"Trạm thay nozzle {slots} ô",
        standard,
        hd,
        {"slots": slots, "slot_pitch_mm": pitch},
        anchors,
        ["Bước ô 20 mm lấy theo mặc định, đo lại theo trạm thật"],
        [("bước ô", float(anchors["slot_1"]["pos"][0]), pitch)],
    )


def build_reject_bin(cfg: dict[str, Any]) -> ModelSpec:
    """Thùng phế."""
    body = primitives.beveled_box((40.0, 40.0, 30.0), bevel=1.0)
    body.apply_translation([0.0, 0.0, 15.0])
    standard = [PartNode("body", body, "plastic_black")]
    hd_body = body.copy()
    cavity = primitives.beveled_box((34.0, 34.0, 26.0), bevel=0.8)
    cavity.apply_translation([0.0, 0.0, 17.0])
    hd_body = primitives.boolean_difference(hd_body, cavity)
    hd = [PartNode("body", hd_body, "plastic_black")]
    return _simple_spec(
        "auxiliary/reject_bin",
        "Thùng phế",
        standard,
        hd,
        {"size_mm": [40.0, 40.0, 30.0]},
        {"base_center": {"pos": [0.0, 0.0, 0.0]}},
        ["Kích thước thùng lấy theo mặc định"],
        [("rộng thùng", float(body.extents[0]), 40.0)],
    )


def build_calib_plate(cfg: dict[str, Any]) -> ModelSpec:
    """Tấm hiệu chuẩn có fiducial khắc nông."""
    plate = primitives.beveled_box((100.0, 100.0, 5.0), bevel=0.6)
    plate.apply_translation([0.0, 0.0, 2.5])
    standard = [PartNode("plate", plate, "aluminum_raw")]
    hd_plate = plate.copy()
    marks = []
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            mark = primitives.cylinder(1.5, 0.6, sections=16)
            mark.apply_translation([sx * 40.0, sy * 40.0, 5.0])
            marks.append(mark)
    hd_plate = primitives.boolean_difference(hd_plate, primitives.merge(marks))
    hd = [PartNode("plate", hd_plate, "aluminum_raw")]
    return _simple_spec(
        "auxiliary/calib_plate",
        "Tấm hiệu chuẩn",
        standard,
        hd,
        {"size_mm": [100.0, 100.0, 5.0], "fiducial_pitch_mm": 80.0},
        {
            "fiducial_0": {"pos": [-40.0, -40.0, 5.0]},
            "fiducial_1": {"pos": [40.0, 40.0, 5.0]},
        },
        ["Vị trí fiducial lấy theo mặc định"],
        [("rộng tấm", float(plate.extents[0]), 100.0)],
    )


def build_vacuum_pump(cfg: dict[str, Any]) -> ModelSpec:
    """Bơm màng DC."""
    body = primitives.beveled_box((120.0, 80.0, 50.0), bevel=1.5)
    body.apply_translation([0.0, 0.0, 25.0])
    head = primitives.cylinder(20.0, 20.0, sections=32)
    head.apply_translation([30.0, 0.0, 60.0])
    standard = [
        PartNode("body", body, "plastic_black"),
        PartNode("head", head, "aluminum_anodized"),
    ]
    hd_body = body.copy()
    ports = []
    for sy in (-1.0, 1.0):
        port = primitives.cylinder(6.0, 12.0, sections=16, axis="X")
        port.apply_translation([-60.0, sy * 20.0, 30.0])
        ports.append(port)
    hd_body = primitives.boolean_union([hd_body, primitives.merge(ports)])
    hd = [
        PartNode("body", hd_body, "plastic_black"),
        PartNode("head", head, "aluminum_anodized"),
    ]
    return _simple_spec(
        "auxiliary/vacuum_pump",
        "Bơm chân không màng DC",
        standard,
        hd,
        {"size_mm": [120.0, 80.0, 60.0]},
        {"base_center": {"pos": [0.0, 0.0, 0.0]}},
        ["Kích thước bơm lấy theo mặc định"],
        [("rộng bơm", float(body.extents[0]), 120.0)],
    )


def build_solenoid_valve(cfg: dict[str, Any]) -> ModelSpec:
    """Van điện từ."""
    body = primitives.beveled_box((60.0, 30.0, 30.0), bevel=0.8)
    body.apply_translation([0.0, 0.0, 15.0])
    standard = [PartNode("body", body, "plastic_black")]
    hd_body = body.copy()
    ports = []
    for sx in (-1.0, 1.0):
        port = primitives.cylinder(4.0, 10.0, sections=16, axis="X")
        port.apply_translation([sx * 32.0, 0.0, 15.0])
        ports.append(port)
    hd_body = primitives.boolean_union([hd_body, primitives.merge(ports)])
    hd = [PartNode("body", hd_body, "plastic_black")]
    return _simple_spec(
        "auxiliary/solenoid_valve",
        "Van điện từ",
        standard,
        hd,
        {"size_mm": [60.0, 30.0, 30.0]},
        {"base_center": {"pos": [0.0, 0.0, 0.0]}},
        ["Kích thước van lấy theo mặc định"],
        [("rộng van", float(body.extents[0]), 60.0)],
    )


def build_pressure_sensor(cfg: dict[str, Any]) -> ModelSpec:
    """Cảm biến áp suất."""
    body = primitives.beveled_box((30.0, 30.0, 30.0), bevel=0.8)
    body.apply_translation([0.0, 0.0, 15.0])
    standard = [PartNode("body", body, "plastic_black")]
    hd_body = body.copy()
    port = primitives.cylinder(4.0, 12.0, sections=16)
    port.apply_translation([0.0, 0.0, 32.0])
    hd_body = primitives.boolean_union([hd_body, port])
    hd = [PartNode("body", hd_body, "plastic_black")]
    return _simple_spec(
        "auxiliary/pressure_sensor",
        "Cảm biến áp suất",
        standard,
        hd,
        {"size_mm": [30.0, 30.0, 30.0]},
        {"base_center": {"pos": [0.0, 0.0, 0.0]}},
        ["Kích thước cảm biến lấy theo mặc định"],
        [("rộng cảm biến", float(body.extents[0]), 30.0)],
    )


def build_vacuum_filter(cfg: dict[str, Any]) -> ModelSpec:
    """Bộ lọc chân không."""
    body = primitives.cylinder(25.0, 80.0, sections=32)
    body.apply_translation([0.0, 0.0, 40.0])
    standard = [PartNode("body", body, "plastic_black")]
    hd_body = body.copy()
    bowl = primitives.tube(22.0, 18.0, 50.0, sections=32)
    bowl.apply_translation([0.0, 0.0, 30.0])
    hd_body = primitives.boolean_union([hd_body, bowl])
    hd = [PartNode("body", hd_body, "plastic_black")]
    return _simple_spec(
        "auxiliary/vacuum_filter",
        "Bộ lọc chân không",
        standard,
        hd,
        {"diameter_mm": 50.0, "height_mm": 80.0},
        {"base_center": {"pos": [0.0, 0.0, 0.0]}},
        ["Kích thước bộ lọc lấy theo mặc định"],
        [("đường kính lọc", float(body.extents[0]), 50.0)],
    )


def build_vacuum_reservoir(cfg: dict[str, Any]) -> ModelSpec:
    """Bình tích chân không."""
    body = primitives.cylinder(50.0, 150.0, sections=40)
    body.apply_translation([0.0, 0.0, 75.0])
    standard = [PartNode("body", body, "aluminum_anodized")]
    hd_body = body.copy()
    caps = []
    for z in (5.0, 145.0):
        cap = primitives.cylinder(52.0, 6.0, sections=40)
        cap.apply_translation([0.0, 0.0, z])
        caps.append(cap)
    hd_body = primitives.boolean_union([hd_body, primitives.merge(caps)])
    hd = [PartNode("body", hd_body, "aluminum_anodized")]
    return _simple_spec(
        "auxiliary/vacuum_reservoir",
        "Bình tích chân không",
        standard,
        hd,
        {"diameter_mm": 100.0, "height_mm": 150.0},
        {"base_center": {"pos": [0.0, 0.0, 0.0]}},
        ["Kích thước bình lấy theo mặc định"],
        [("đường kính bình", float(body.extents[0]), 100.0)],
    )


def build_estop_button(cfg: dict[str, Any]) -> ModelSpec:
    """Nút dừng khẩn."""
    base = primitives.cylinder(20.0, 10.0, sections=32)
    base.apply_translation([0.0, 0.0, 5.0])
    head = primitives.cylinder(15.0, 12.0, sections=32)
    head.apply_translation([0.0, 0.0, 16.0])
    body = primitives.boolean_union([base, head])
    standard = [PartNode("body", body, "plastic_black")]
    hd_body = body.copy()
    ring = primitives.tube(20.0, 17.0, 4.0, sections=32)
    ring.apply_translation([0.0, 0.0, 12.0])
    hd_body = primitives.boolean_union([hd_body, ring])
    hd = [PartNode("body", hd_body, "plastic_black")]
    return _simple_spec(
        "auxiliary/estop_button",
        "Nút dừng khẩn",
        standard,
        hd,
        {"diameter_mm": 40.0, "height_mm": 50.0},
        {"base_center": {"pos": [0.0, 0.0, 0.0]}},
        ["Kích thước nút lấy theo mặc định"],
        [("đường kính nút", float(base.extents[0]), 40.0)],
    )


def build_control_box(cfg: dict[str, Any]) -> ModelSpec:
    """Hộp điện có lỗ thoáng."""
    body = primitives.beveled_box((400.0, 300.0, 150.0), bevel=2.0)
    body.apply_translation([0.0, 0.0, 75.0])
    standard = [PartNode("body", body, "aluminum_anodized")]
    hd_body = body.copy()
    vents = []
    for index in range(6):
        vent = primitives.beveled_box((300.0, 6.0, 4.0), bevel=0.5)
        vent.apply_translation([0.0, -150.0, 30.0 + index * 18.0])
        vents.append(vent)
    hd_body = primitives.boolean_difference(hd_body, primitives.merge(vents))
    hd = [PartNode("body", hd_body, "aluminum_anodized")]
    return _simple_spec(
        "auxiliary/control_box",
        "Hộp điện",
        standard,
        hd,
        {"size_mm": [400.0, 300.0, 150.0]},
        {"base_center": {"pos": [0.0, 0.0, 0.0]}},
        ["Kích thước hộp lấy theo mặc định"],
        [("rộng hộp", float(body.extents[0]), 400.0)],
    )


def _enclosure_nodes(cfg: dict[str, Any], detailed: bool) -> list[PartNode]:
    """Vỏ máy: khung nhôm + tấm mica, mỗi tấm một node để ẩn riêng."""
    frame = cfg["frame"]
    width = float(frame["base_plate"]["width_mm"])
    depth = float(frame["base_plate"]["depth_mm"])
    offset_x, offset_y = (float(value) for value in frame["work_origin_offset_mm"])
    height = 800.0
    x0, x1 = -offset_x, width - offset_x
    y0, y1 = -offset_y, depth - offset_y
    nodes: list[PartNode] = []
    posts = []
    for x in (x0, x1):
        for y in (y0, y1):
            post = primitives.beveled_box((40.0, 40.0, height), bevel=1.0)
            post.apply_translation([x, y, height / 2.0])
            posts.append(post)
    nodes.append(PartNode("posts", primitives.merge(posts), "aluminum_anodized"))
    panels = {
        "panel_front": ((x1 - x0, 3.0, height - 80.0), ((x0 + x1) / 2.0, y0, height / 2.0)),
        "panel_back": ((x1 - x0, 3.0, height - 80.0), ((x0 + x1) / 2.0, y1, height / 2.0)),
        "panel_left": ((3.0, y1 - y0, height - 80.0), (x0, (y0 + y1) / 2.0, height / 2.0)),
        "panel_right": ((3.0, y1 - y0, height - 80.0), (x1, (y0 + y1) / 2.0, height / 2.0)),
        "panel_top": ((x1 - x0, y1 - y0, 3.0), ((x0 + x1) / 2.0, (y0 + y1) / 2.0, height - 1.5)),
    }
    for name, (size, position) in panels.items():
        panel = primitives.beveled_box(size, bevel=0.5)
        panel.apply_translation(list(position))
        nodes.append(PartNode(name, panel, "glass_clear"))
    if detailed:
        rails = []
        for z in (200.0, 400.0, 600.0):
            rail = primitives.beveled_box((x1 - x0, 20.0, 20.0), bevel=0.6)
            rail.apply_translation([(x0 + x1) / 2.0, y0, z])
            rails.append(rail)
        nodes.append(PartNode("rails", primitives.merge(rails), "aluminum_anodized"))
    return nodes


def build_enclosure(cfg: dict[str, Any]) -> ModelSpec:
    """Vỏ máy: khung + tấm mica, loại may_home."""
    standard = _enclosure_nodes(cfg, detailed=False)
    hd = _enclosure_nodes(cfg, detailed=True)
    bbox = primitives.bbox_of([part.mesh for part in standard])
    return ModelSpec(
        id="auxiliary/enclosure",
        ten="Vỏ máy",
        dot="G6",
        nhom="auxiliary",
        kieu_goc="may_home",
        goc="Gốc vùng làm việc trên mặt tấm đế",
        truc="Z hướng lên",
        chuyen_dong="none",
        simlab_node="cover",
        anchors={"work_origin": {"pos": [0.0, 0.0, 0.0]}},
        vat_lieu=["aluminum_anodized", "glass_clear"],
        extra_materials=[],
        params={"height_mm": 800.0},
        nguon_kich_thuoc="Đặc tả bộ mô hình mục 6 (mặc định)",
        assumptions=["Chiều cao vỏ 800 mm và chiều dày tấm mica lấy theo mặc định"],
        expected_bbox=bbox,
        standard=standard,
        hd=hd,
        catalog_checks=[
            ("cao vỏ", float(bbox[1][2] - bbox[0][2]), 800.0),
        ],
    )


def build_drag_chain_link(cfg: dict[str, Any]) -> ModelSpec:
    """Một mắt xích dẫn cáp, gốc tại tâm chốt sau."""
    body = primitives.beveled_box((30.0, 20.0, 20.0), bevel=1.0)
    body.apply_translation([0.0, 0.0, 0.0])
    standard = [PartNode("body", body, "plastic_black")]
    hd_body = body.copy()
    pins = []
    for sx in (-1.0, 1.0):
        pin = primitives.cylinder(3.0, 24.0, sections=16, axis="Y")
        pin.apply_translation([sx * 15.0, 0.0, 0.0])
        pins.append(pin)
    hd_body = primitives.boolean_union([hd_body, primitives.merge(pins)])
    hd = [PartNode("body", hd_body, "plastic_black")]
    return _simple_spec(
        "auxiliary/drag_chain_link",
        "Mắt xích dẫn cáp",
        standard,
        hd,
        {"length_mm": 30.0},
        {
            "prev_pin": {"pos": [-15.0, 0.0, 0.0], "dir": [0.0, 1.0, 0.0]},
            "next_pin": {"pos": [15.0, 0.0, 0.0], "dir": [0.0, 1.0, 0.0]},
        },
        ["Kích thước mắt xích lấy theo mặc định"],
        [("dài mắt xích", float(body.extents[0]), 30.0)],
    )


def build_all(cfg: dict[str, Any]) -> list[ModelSpec]:
    """Toàn bộ mô hình đợt G6 phần phụ trợ."""
    return [
        build_nozzle_changer(cfg),
        build_reject_bin(cfg),
        build_calib_plate(cfg),
        build_vacuum_pump(cfg),
        build_solenoid_valve(cfg),
        build_pressure_sensor(cfg),
        build_vacuum_filter(cfg),
        build_vacuum_reservoir(cfg),
        build_estop_button(cfg),
        build_control_box(cfg),
        build_enclosure(cfg),
        build_drag_chain_link(cfg),
    ]
