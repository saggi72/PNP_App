"""Tests of the V06 asset loader: STL/OBJ/GLB, transforms, cache and warnings."""
from __future__ import annotations

import os
from pathlib import Path

import numpy as np
import pytest
import pyvista as pv

from pnp_simlab.view3d.assets import ModelCache, ModelSource, bounds_warning


@pytest.fixture()
def models_dir(tmp_path: Path) -> Path:
    return tmp_path


def _save_box(path: Path, x: float = 10.0, y: float = 20.0, z: float = 10.0) -> None:
    pv.Box(bounds=(0.0, x, 0.0, y, 0.0, z)).save(path)


def test_load_stl(models_dir: Path) -> None:
    _save_box(models_dir / "box.stl")
    cache = ModelCache(models_dir)
    mesh = cache.load(ModelSource(file="box.stl"))
    size = np.array(mesh.bounds[1::2]) - np.array(mesh.bounds[0::2])
    assert np.allclose(size, [10.0, 20.0, 10.0], atol=0.01)


def test_load_obj(models_dir: Path) -> None:
    _save_box(models_dir / "box.obj")
    cache = ModelCache(models_dir)
    mesh = cache.load(ModelSource(file="box.obj"))
    assert mesh.n_points > 0
    size = np.array(mesh.bounds[1::2]) - np.array(mesh.bounds[0::2])
    assert np.allclose(size, [10.0, 20.0, 10.0], atol=0.01)


def test_load_glb(models_dir: Path) -> None:
    path = models_dir / "box.glb"
    plotter = pv.Plotter(off_screen=True)
    plotter.add_mesh(pv.Box(bounds=(0.0, 10.0, 0.0, 20.0, 0.0, 10.0)))
    plotter.export_gltf(str(path))
    plotter.close()
    cache = ModelCache(models_dir)
    mesh = cache.load(ModelSource(file="box.glb"))
    assert mesh.n_points > 0
    # The loader restores the Z-up machine frame after the glTF roundtrip.
    size = np.array(mesh.bounds[1::2]) - np.array(mesh.bounds[0::2])
    assert np.allclose(size, [10.0, 20.0, 10.0], atol=0.5)


def test_scale_offset_rotation(models_dir: Path) -> None:
    _save_box(models_dir / "box.stl")
    cache = ModelCache(models_dir)
    mesh = cache.load(
        ModelSource(
            file="box.stl",
            scale=2.0,
            offset_mm=(5.0, 0.0, 0.0),
            rotation_deg=(0.0, 0.0, 90.0),
        )
    )
    size = np.array(mesh.bounds[1::2]) - np.array(mesh.bounds[0::2])
    assert np.allclose(size, [40.0, 20.0, 20.0], atol=0.01)
    # Transforms apply around the origin: scale, then rotate, then translate.
    center = (np.array(mesh.bounds[1::2]) + np.array(mesh.bounds[0::2])) / 2.0
    assert np.allclose(center, [-15.0, 10.0, 10.0], atol=0.01)


def test_cache_reuses_and_invalidates(models_dir: Path) -> None:
    path = models_dir / "box.stl"
    _save_box(path)
    cache = ModelCache(models_dir)
    cache.load(ModelSource(file="box.stl"))
    cache.load(ModelSource(file="box.stl"))
    assert len(cache) == 1
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    cache.load(ModelSource(file="box.stl"))
    assert len(cache) == 2


def test_missing_file_raises(models_dir: Path) -> None:
    cache = ModelCache(models_dir)
    with pytest.raises(FileNotFoundError):
        cache.load(ModelSource(file="missing.stl"))


def test_load_parts_keeps_glb_materials(models_dir: Path) -> None:
    """GLB từ trimesh giữ tên vật liệu từng node và đọc đúng trục."""
    trimesh = pytest.importorskip("trimesh")
    from trimesh.visual.material import PBRMaterial

    scene = trimesh.Scene()
    for name, material, offset in (
        ("a", "plastic_black", (0.0, 0.0, 0.0)),
        ("b", "steel_ground", (20.0, 0.0, 0.0)),
    ):
        box = trimesh.creation.box((10.0, 20.0, 10.0))
        box.apply_translation(offset)
        box.visual = trimesh.visual.TextureVisuals(
            material=PBRMaterial(name=material, baseColorFactor=[0.5, 0.5, 0.5, 1.0])
        )
        scene.add_geometry(box, node_name=name, geom_name=name)
    scene.export(models_dir / "parts.glb", file_type="glb")

    cache = ModelCache(models_dir)
    parts = cache.load_parts(ModelSource(file="parts.glb"))
    assert [material for _mesh, material in parts] == ["plastic_black", "steel_ground"]
    # trimesh ghi đúng trục: không xoay thêm, bounds khớp box gốc.
    assert np.allclose(parts[0][0].bounds, [-5.0, 5.0, -10.0, 10.0, -5.0, 5.0], atol=0.01)
    assert np.allclose(parts[1][0].bounds, [15.0, 25.0, -10.0, 10.0, -5.0, 5.0], atol=0.01)


def test_load_parts_single_mesh_for_stl(models_dir: Path) -> None:
    """STL trả một phần duy nhất, không có tên vật liệu."""
    _save_box(models_dir / "box.stl")
    cache = ModelCache(models_dir)
    parts = cache.load_parts(ModelSource(file="box.stl"))
    assert len(parts) == 1
    assert parts[0][1] is None


def test_bounds_warning(models_dir: Path) -> None:
    _save_box(models_dir / "box.stl")
    cache = ModelCache(models_dir)
    mesh = cache.load(ModelSource(file="box.stl"))
    assert bounds_warning(mesh, (10.0, 20.0, 10.0)) is None
    warning = bounds_warning(mesh, (20.0, 20.0, 10.0))
    assert warning is not None
    assert "deviates" in warning
