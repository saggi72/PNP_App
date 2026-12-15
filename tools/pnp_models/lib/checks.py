"""Kiểm tra tự động mô hình theo mục 8 của đặc tả.

Mỗi mô hình được kiểm tra: bounding box đọc lại từ GLB, đọc bằng pyvista,
tên vật liệu, NaN/mặt suy biến, ngân sách tam giác, kín nước (cảnh báo),
anchors nằm trong bounding box và kích thước catalog chính.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import trimesh

from tools.pnp_models.lib import materials
from tools.pnp_models.lib.export import ModelSpec

BBOX_TOLERANCE_MM = 0.01
TRIANGLE_BUDGET = {"chuan": 20000, "hd": 200000}
# Cụm lớn (đầu máy, feeder, gantry, toàn máy) được ngân sách rộng hơn.
BIG_ASSEMBLY_BUDGET = {"chuan": 60000, "hd": 200000}
BIG_ASSEMBLY_GROUPS = {"head", "feeder", "motion", "preview"}
DEGENERATE_AREA = 1e-9


@dataclass
class CheckResult:
    """Kết quả một phép kiểm tra."""

    model: str
    name: str
    ok: bool
    message: str


def _load_scene(path: Path) -> trimesh.Scene:
    loaded = trimesh.load(path, force="scene")
    if not isinstance(loaded, trimesh.Scene):
        scene = trimesh.Scene()
        scene.add_geometry(loaded, node_name=path.stem, geom_name=path.stem)
        return scene
    return loaded


def _scene_bounds(scene: trimesh.Scene) -> np.ndarray:
    bounds = [geometry.bounds for geometry in scene.geometry.values()]
    stacked = np.array(bounds)
    return np.array([stacked[:, 0].min(axis=0), stacked[:, 1].max(axis=0)])


def _check_bbox(spec: ModelSpec, scene: trimesh.Scene) -> CheckResult:
    expected = np.array(spec.expected_bbox)
    actual = _scene_bounds(scene)
    ok = bool(np.allclose(actual, expected, atol=BBOX_TOLERANCE_MM))
    message = f"bbox {np.round(actual, 3).tolist()} kỳ vọng {np.round(expected, 3).tolist()}"
    return CheckResult(spec.id, "bbox GLB", ok, message)


def _check_pyvista(spec: ModelSpec, path: Path) -> CheckResult:
    try:
        import pyvista as pv
    except ImportError:
        return CheckResult(spec.id, "bbox pyvista", True, "bỏ qua: không có pyvista")
    mesh = pv.read(path)
    actual = np.array([mesh.bounds[0::2], mesh.bounds[1::2]])
    expected = np.array(spec.expected_bbox)
    ok = bool(np.allclose(actual, expected, atol=BBOX_TOLERANCE_MM))
    message = f"pyvista đọc được, bbox {np.round(actual, 3).tolist()}"
    return CheckResult(spec.id, "bbox pyvista", ok, message)


def _check_materials(spec: ModelSpec, scene: trimesh.Scene) -> CheckResult:
    names = set()
    for geometry in scene.geometry.values():
        material = getattr(geometry.visual, "material", None)
        name = getattr(material, "name", None)
        if name is None:
            return CheckResult(spec.id, "vật liệu", False, "có chi tiết thiếu tên vật liệu")
        names.add(name)
    unknown = sorted(name for name in names if name not in materials.ALL_MATERIALS)
    ok = not unknown
    message = f"vật liệu {sorted(names)}" + (f", lạ: {unknown}" if unknown else "")
    return CheckResult(spec.id, "vật liệu", ok, message)


def _check_mesh_quality(spec: ModelSpec, scene: trimesh.Scene) -> list[CheckResult]:
    results: list[CheckResult] = []
    nan_found = False
    degenerate = 0
    not_watertight: list[str] = []
    for name, geometry in scene.geometry.items():
        if not np.isfinite(geometry.vertices).all():
            nan_found = True
        areas = geometry.area_faces
        degenerate += int(np.count_nonzero(areas < DEGENERATE_AREA))
        if not geometry.is_watertight:
            not_watertight.append(name)
    results.append(
        CheckResult(spec.id, "NaN", not nan_found, "không có NaN" if not nan_found else "có NaN")
    )
    results.append(
        CheckResult(
            spec.id,
            "mặt suy biến",
            degenerate == 0,
            f"{degenerate} mặt suy biến",
        )
    )
    results.append(
        CheckResult(
            spec.id,
            "kín nước",
            True,
            "kín nước" if not not_watertight else f"cảnh báo: không kín {not_watertight}",
        )
    )
    return results


def _check_triangles(spec: ModelSpec, scene: trimesh.Scene, lod: str) -> CheckResult:
    count = int(sum(len(geometry.faces) for geometry in scene.geometry.values()))
    if spec.nhom in BIG_ASSEMBLY_GROUPS:
        budget = BIG_ASSEMBLY_BUDGET[lod]
    else:
        budget = TRIANGLE_BUDGET[lod]
    ok = count <= budget
    return CheckResult(spec.id, f"tam giác {lod}", ok, f"{count} / {budget}")


def _check_anchors(spec: ModelSpec) -> CheckResult:
    bbox_min = np.array(spec.expected_bbox[0])
    bbox_max = np.array(spec.expected_bbox[1])
    bad: list[str] = []
    checked = 0
    for name, anchor in spec.anchors.items():
        if anchor.get("virtual"):
            continue
        position = np.array(anchor["pos"], dtype=float)
        checked += 1
        if np.any(position < bbox_min - BBOX_TOLERANCE_MM) or np.any(
            position > bbox_max + BBOX_TOLERANCE_MM
        ):
            bad.append(name)
    ok = not bad
    message = f"{checked} anchors" + (f", ngoài bbox: {bad}" if bad else "")
    return CheckResult(spec.id, "anchors", ok, message)


def _check_catalog(spec: ModelSpec) -> CheckResult:
    bad: list[str] = []
    for label, actual, expected in spec.catalog_checks:
        if abs(actual - expected) > BBOX_TOLERANCE_MM:
            bad.append(f"{label}: {actual:.3f} ≠ {expected:.3f}")
    ok = not bad
    message = f"{len(spec.catalog_checks)} kích thước catalog" + (
        f", sai: {bad}" if bad else ""
    )
    return CheckResult(spec.id, "catalog", ok, message)


def run_checks(spec: ModelSpec, output_dir: Path) -> list[CheckResult]:
    """Chạy toàn bộ kiểm tra cho một mô hình đã xuất."""
    results: list[CheckResult] = []
    glb_path = output_dir / f"{spec.id}.glb"
    hd_path = output_dir / f"{spec.id}_hd.glb"
    if not glb_path.exists():
        results.append(CheckResult(spec.id, "file GLB", False, f"thiếu {glb_path}"))
        return results
    scene = _load_scene(glb_path)
    results.append(_check_bbox(spec, scene))
    results.append(_check_pyvista(spec, glb_path))
    results.append(_check_materials(spec, scene))
    results.extend(_check_mesh_quality(spec, scene))
    results.append(_check_triangles(spec, scene, "chuan"))
    if hd_path.exists():
        hd_scene = _load_scene(hd_path)
        results.append(_check_triangles(spec, hd_scene, "hd"))
    else:
        results.append(CheckResult(spec.id, "tam giác hd", False, f"thiếu {hd_path}"))
    results.append(_check_anchors(spec))
    results.append(_check_catalog(spec))
    return results


def print_results(results: list[CheckResult]) -> bool:
    """In bảng ĐẠT/LỖI; trả về True khi mọi phép kiểm tra đạt."""
    width = max(len(result.name) for result in results) if results else 10
    all_ok = True
    for result in results:
        status = "ĐẠT " if result.ok else "LỖI "
        if not result.ok:
            all_ok = False
        print(f"  [{status}] {result.model:<28} {result.name:<{width}} {result.message}")
    return all_ok
