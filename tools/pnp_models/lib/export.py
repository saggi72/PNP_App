"""Xuất mô hình: GLB (Chuẩn + Chi tiết), STL nhị phân, manifest và layout snippet.

Quy ước GLB cho SimLab: số đo mm, Z hướng lên (cố ý khác chuẩn glTF để SimLab
dùng scale 1.0). Tuỳ chọn --gltf-std ghi thêm bản mét, Y hướng lên.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import trimesh
import yaml

from tools.pnp_models.lib import materials


@dataclass
class PartNode:
    """Một chi tiết con trong GLB: tên node, lưới và tên vật liệu."""

    node: str
    mesh: trimesh.Trimesh
    material: str


@dataclass
class ModelSpec:
    """Đặc tả một mô hình: thông tin manifest, anchors và các chi tiết con."""

    id: str
    ten: str
    dot: str
    nhom: str
    kieu_goc: str
    goc: str
    truc: str
    chuyen_dong: str
    simlab_node: str
    anchors: dict[str, dict[str, list[float]]]
    vat_lieu: list[str]
    extra_materials: list[str]
    params: dict[str, Any]
    nguon_kich_thuoc: str
    assumptions: list[str]
    expected_bbox: tuple[tuple[float, float, float], tuple[float, float, float]]
    standard: list[PartNode]
    hd: list[PartNode]
    catalog_checks: list[tuple[str, float, float]] = field(default_factory=list)


def _plain(value: Any) -> Any:
    """Đổi kiểu numpy sang kiểu Python để ghi YAML sạch."""
    if isinstance(value, dict):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if isinstance(value, (np.floating, float)):
        return round(float(value), 6)
    if isinstance(value, (np.integer, int)):
        return int(value)
    return value


def _scene_from_nodes(nodes: list[PartNode]) -> trimesh.Scene:
    """Dựng trimesh.Scene với tên node và vật liệu PBR đúng bảng."""
    scene = trimesh.Scene()
    for part in nodes:
        mesh = part.mesh.copy()
        mesh.visual = trimesh.visual.TextureVisuals(
            material=materials.pbr_material(part.material)
        )
        scene.add_geometry(mesh, node_name=part.node, geom_name=part.node)
    return scene


def _gltf_std_scene(scene: trimesh.Scene) -> trimesh.Scene:
    """Bản chuẩn glTF: mét, Y hướng lên (chỉ để mở bằng phần mềm khác)."""
    rotate = trimesh.transformations.rotation_matrix(-np.pi / 2.0, [1.0, 0.0, 0.0])
    scale = np.eye(4)
    scale[:3, :3] *= 0.001
    transform = scale @ rotate
    converted = trimesh.Scene()
    for name, geometry in scene.geometry.items():
        mesh = geometry.copy()
        mesh.apply_transform(transform)
        converted.add_geometry(mesh, node_name=name, geom_name=name)
    return converted


def _triangle_count(nodes: list[PartNode]) -> int:
    return int(sum(len(part.mesh.faces) for part in nodes))


def export_model(
    spec: ModelSpec,
    output_dir: Path,
    lods: tuple[str, ...] = ("chuan", "hd"),
    gltf_std_dir: Path | None = None,
) -> dict[str, Any]:
    """Ghi GLB Chuẩn/Chi tiết, STL nhị phân và trả về thống kê file."""
    target = output_dir / f"{spec.id}.glb"
    target.parent.mkdir(parents=True, exist_ok=True)
    stats: dict[str, Any] = {
        "tam_giac": {
            "chuan": _triangle_count(spec.standard),
            "hd": _triangle_count(spec.hd),
        },
        "files": {},
    }
    if "chuan" in lods:
        scene = _scene_from_nodes(spec.standard)
        scene.export(target, file_type="glb")
        stats["files"]["glb"] = f"{spec.id}.glb"
        stl_path = output_dir / f"{spec.id}.stl"
        merged = trimesh.util.concatenate([part.mesh for part in spec.standard])
        merged.export(stl_path, file_type="stl")
        stats["files"]["stl"] = f"{spec.id}.stl"
        if gltf_std_dir is not None:
            std_path = gltf_std_dir / f"{spec.id}.glb"
            std_path.parent.mkdir(parents=True, exist_ok=True)
            _gltf_std_scene(scene).export(std_path, file_type="glb")
            stats["files"]["gltf_std"] = str(std_path)
    if "hd" in lods:
        hd_scene = _scene_from_nodes(spec.hd)
        hd_path = output_dir / f"{spec.id}_hd.glb"
        hd_scene.export(hd_path, file_type="glb")
        stats["files"]["glb_hd"] = f"{spec.id}_hd.glb"
    return stats


def manifest_entry(spec: ModelSpec, stats: dict[str, Any]) -> dict[str, Any]:
    """Một mục manifest theo mục 10 của đặc tả."""
    bbox_min, bbox_max = spec.expected_bbox
    return {
        "id": spec.id,
        "ten": spec.ten,
        "dot": spec.dot,
        "nhom": spec.nhom,
        "files": {
            "glb": stats["files"].get("glb"),
            "glb_hd": stats["files"].get("glb_hd"),
            "stl": stats["files"].get("stl"),
        },
        "kieu_goc": spec.kieu_goc,
        "goc": spec.goc,
        "truc": spec.truc,
        "chuyen_dong": spec.chuyen_dong,
        "simlab_node": spec.simlab_node,
        "bbox_mm": {"min": list(bbox_min), "max": list(bbox_max)},
        "anchors": spec.anchors,
        "vat_lieu": spec.vat_lieu,
        "extra_materials": spec.extra_materials,
        "params": spec.params,
        "nguon_kich_thuoc": spec.nguon_kich_thuoc,
        "assumptions": spec.assumptions,
        "tam_giac": stats["tam_giac"],
        "model_source": {
            "file": f"{spec.id}.glb",
            "scale": 1.0,
            "offset_mm": [0.0, 0.0, 0.0],
            "rotation_deg": [0.0, 0.0, 0.0],
        },
    }


def write_manifest(entries: list[dict[str, Any]], path: Path) -> None:
    """Ghi manifest.yaml, giữ các mục cũ của đợt trước và thay mục trùng id."""
    existing: dict[str, dict[str, Any]] = {}
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for item in data.get("models", []):
            existing[item["id"]] = item
    for entry in entries:
        existing[entry["id"]] = entry
    ordered = [existing[key] for key in sorted(existing)]
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(
        {"models": _plain(ordered)}, allow_unicode=True, sort_keys=False
    )
    path.write_text(text, encoding="utf-8")


def write_layout_snippet(entries: list[dict[str, Any]], path: Path) -> None:
    """Ghi layout_snippet.yaml: model_source của mọi mô hình để dán vào layout."""
    existing: dict[str, dict[str, Any]] = {}
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        existing.update(data)
    for entry in entries:
        existing[entry["id"]] = entry["model_source"]
    ordered = {key: existing[key] for key in sorted(existing)}
    path.parent.mkdir(parents=True, exist_ok=True)
    text = yaml.safe_dump(_plain(ordered), allow_unicode=True, sort_keys=False)
    path.write_text(text, encoding="utf-8")
