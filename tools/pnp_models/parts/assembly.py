"""Đợt G7 — Tổng hợp: lắp toàn máy ở home và kiểm tra chồng lấn."""
from __future__ import annotations

from typing import Any

import numpy as np

from tools.pnp_models.lib import primitives
from tools.pnp_models.lib.export import ModelSpec, PartNode
from tools.pnp_models.parts import auxiliary, feeder, fixture, frame, head, motion, vision


def _translated(nodes: list[PartNode], offset: tuple[float, float, float], prefix: str) -> list[PartNode]:
    """Dịch một cụm node và đổi tiền tố tên node."""
    result = []
    for part in nodes:
        mesh = part.mesh.copy()
        mesh.apply_translation(list(offset))
        result.append(PartNode(f"{prefix}_{part.node}", mesh, part.material))
    return result


def _machine_nodes(cfg: dict[str, Any]) -> list[PartNode]:
    """Lắp toàn bộ máy ở vị trí home bằng anchors."""
    nodes: list[PartNode] = []
    nodes.extend(_translated(frame._frame_base_nodes(cfg, detailed=False), (0.0, 0.0, 0.0), "frame"))
    nodes.extend(_translated(motion._gantry_nodes(cfg, detailed=False), (0.0, 0.0, 0.0), "gantry"))
    nodes.extend(_translated(motion._carriage_x_nodes(cfg, detailed=False), (0.0, 0.0, 0.0), "carriage"))
    nodes.extend(_translated(head._head_base_nodes(cfg, detailed=False), (0.0, 0.0, 0.0), "head"))
    nodes.extend(_translated(head._z_slide_nodes(cfg, detailed=False), (0.0, 0.0, 0.0), "z1"))
    nodes.extend(_translated(head._z_slide_nodes(cfg, detailed=False), (30.0, 0.0, 0.0), "z2"))
    holder = head.build_nozzle_holder(cfg)
    nodes.extend(_translated(holder.standard, (0.0, 0.0, 65.0), "holder1"))
    nodes.extend(_translated(holder.standard, (30.0, 0.0, 65.0), "holder2"))
    nozzle = head.build_nozzle(cfg, "503")
    nodes.extend(_translated(nozzle.standard, (0.0, 0.0, 45.0), "nozzle1"))
    nodes.extend(_translated(nozzle.standard, (30.0, 0.0, 45.0), "nozzle2"))
    cam_top = vision.build_cam_top(cfg)
    nodes.extend(_translated(cam_top.standard, (-50.0, 0.0, 100.0), "cam_top"))
    cam_bottom = vision.build_cam_bottom(cfg)
    nodes.extend(_translated(cam_bottom.standard, (355.0, 50.0, 0.0), "cam_bottom"))
    bank = feeder.build_feeder_bank(cfg)
    nodes.extend(_translated(bank.standard, (0.0, 340.0, 28.0), "bank"))
    feeder_8 = feeder.build_feeder_elec(cfg, 8)
    nodes.extend(_translated(feeder_8.standard, (0.0, 340.0, 28.0), "feeder_8"))
    table = fixture.build_pcb_clamp_table(cfg)
    nodes.extend(_translated(table.standard, (100.0, 100.0, 0.0), "table"))
    changer = auxiliary.build_nozzle_changer(cfg)
    nodes.extend(_translated(changer.standard, (300.0, 300.0, 0.0), "changer"))
    enclosure = auxiliary.build_enclosure(cfg)
    nodes.extend(_translated(enclosure.standard, (0.0, 0.0, 0.0), "enclosure"))
    return nodes


def build_machine_preview(cfg: dict[str, Any]) -> ModelSpec:
    """Lắp toàn bộ máy ở home, chỉ để xem."""
    nodes = _machine_nodes(cfg)
    bbox = primitives.bbox_of([part.mesh for part in nodes])
    return ModelSpec(
        id="preview/machine_preview",
        ten="Toàn máy ở home (chỉ để xem)",
        dot="G7",
        nhom="preview",
        kieu_goc="may_home",
        goc="Gốc vùng làm việc trên mặt tấm đế",
        truc="Z hướng lên",
        chuyen_dong="none",
        simlab_node="preview",
        anchors={"work_origin": {"pos": [0.0, 0.0, 0.0]}},
        vat_lieu=sorted({part.material for part in nodes}),
        extra_materials=["led_white", "led_green", "led_red"],
        params={"layout": "co_ban_2_nozzle"},
        nguon_kich_thuoc="Lắp từ các mô hình G1–G6 bằng anchors",
        assumptions=["Chỉ để xem, SimLab không dùng mô hình này"],
        expected_bbox=bbox,
        standard=nodes,
        hd=nodes,
        catalog_checks=[],
    )


def _moving_bbox(cfg: dict[str, Any], x: float, y: float, z: float) -> tuple[np.ndarray, np.ndarray]:
    """Bounding box của cụm đầu máy chuyển động tại vị trí (X, Y, Z)."""
    nodes: list[PartNode] = []
    nodes.extend(head._head_base_nodes(cfg, detailed=False))
    nodes.extend(head._z_slide_nodes(cfg, detailed=False))
    nodes.extend(_translated(head._z_slide_nodes(cfg, detailed=False), (30.0, 0.0, 0.0), "z2"))
    holder = head.build_nozzle_holder(cfg)
    nodes.extend(_translated(holder.standard, (0.0, 0.0, 65.0), "holder1"))
    nodes.extend(_translated(holder.standard, (30.0, 0.0, 65.0), "holder2"))
    nozzle = head.build_nozzle(cfg, "503")
    nodes.extend(_translated(nozzle.standard, (0.0, 0.0, 45.0), "nozzle1"))
    nodes.extend(_translated(nozzle.standard, (30.0, 0.0, 45.0), "nozzle2"))
    cam_top = vision.build_cam_top(cfg)
    nodes.extend(_translated(cam_top.standard, (-50.0, 0.0, 100.0), "cam_top"))
    low, high = primitives.bbox_of([part.mesh for part in nodes])
    return np.array(low) + [x, y, z], np.array(high) + [x, y, z]


def _fixed_parts(cfg: dict[str, Any]) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Bounding box của các cụm cố định quan trọng."""
    parts: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    bank = feeder.build_feeder_bank(cfg)
    low, high = primitives.bbox_of([part.mesh for part in bank.standard])
    parts["feeder_bank"] = (np.array(low) + [0.0, 340.0, 28.0], np.array(high) + [0.0, 340.0, 28.0])
    feeder_8 = feeder.build_feeder_elec(cfg, 8)
    low, high = primitives.bbox_of([part.mesh for part in feeder_8.standard])
    parts["feeder_8"] = (np.array(low) + [0.0, 340.0, 28.0], np.array(high) + [0.0, 340.0, 28.0])
    cam_bottom = vision.build_cam_bottom(cfg)
    low, high = primitives.bbox_of([part.mesh for part in cam_bottom.standard])
    parts["cam_bottom"] = (np.array(low) + [355.0, 50.0, 0.0], np.array(high) + [355.0, 50.0, 0.0])
    table = fixture.build_pcb_clamp_table(cfg)
    low, high = primitives.bbox_of([part.mesh for part in table.standard])
    parts["pcb_clamp_table"] = (np.array(low) + [100.0, 100.0, 0.0], np.array(high) + [100.0, 100.0, 0.0])
    changer = auxiliary.build_nozzle_changer(cfg)
    low, high = primitives.bbox_of([part.mesh for part in changer.standard])
    parts["nozzle_changer"] = (np.array(low) + [300.0, 300.0, 0.0], np.array(high) + [300.0, 300.0, 0.0])
    return parts


def overlap_report(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Bảng chồng lấn giữa cụm chuyển động và cụm cố định."""
    travel_x = float(cfg["motion"]["travel"]["x_mm"])
    travel_y = float(cfg["motion"]["travel"]["y_mm"])
    z_travel = float(cfg["motion"]["travel"]["z_mm"])
    fixed = _fixed_parts(cfg)
    rows: list[dict[str, Any]] = []
    positions = [
        ("home", 0.0, 0.0),
        ("góc (0,0)", 0.0, 0.0),
        ("góc (Xmax,0)", travel_x, 0.0),
        ("góc (0,Ymax)", 0.0, travel_y),
        ("góc (Xmax,Ymax)", travel_x, travel_y),
    ]
    for label, x, y in positions:
        for z_label, z in (("Z đỉnh", 0.0), ("Z đáy", -z_travel)):
            low, high = _moving_bbox(cfg, x, y, z)
            for name, (f_low, f_high) in fixed.items():
                overlap = np.minimum(high, f_high) - np.maximum(low, f_low)
                if np.all(overlap > 0.0):
                    rows.append(
                        {
                            "vi_tri": label,
                            "z": z_label,
                            "co_dinh": name,
                            "the_tich_mm3": float(np.prod(overlap)),
                        }
                    )
    return rows


def build_all(cfg: dict[str, Any]) -> list[ModelSpec]:
    """Toàn bộ mô hình đợt G7."""
    return [build_machine_preview(cfg)]
