"""Tests of the model_source wiring: GLB/STL models replace procedural shapes."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from pnp_simlab.model.layout import Layout
from pnp_simlab.view3d.builder import build_scene

TOOL_MODELS = Path(__file__).resolve().parents[3] / "assets" / "models"
TOOL_PUMP = TOOL_MODELS / "auxiliary" / "vacuum_pump.glb"


def _layout_with_pump(model_source: object) -> Layout:
    return Layout.model_validate(
        {
            "name": "model_source_test",
            "components": [
                {"id": "area", "kind": "work_area"},
                {"id": "gantry", "kind": "gantry"},
                {"id": "head", "kind": "head"},
                {"id": "pump", "kind": "vacuum_pump", "model_source": model_source},
            ],
        }
    )


def _export_box_glb(path: Path) -> None:
    """GLB một node, box 30 x 30 x 30 đặt trên mặt đáy z = 0."""
    trimesh = pytest.importorskip("trimesh")
    scene = trimesh.Scene()
    box = trimesh.creation.box((30.0, 30.0, 30.0))
    box.apply_translation((0.0, 0.0, 15.0))
    scene.add_geometry(box, node_name="body", geom_name="body")
    scene.export(path, file_type="glb")


def test_model_source_replaces_procedural_mesh(tmp_path: Path) -> None:
    """model_source nạp GLB thay hình thủ tục, giữ vị trí node của layout."""
    glb = tmp_path / "pump.glb"
    _export_box_glb(glb)
    layout = _layout_with_pump({"file": str(glb)})
    graph = build_scene(layout)
    meshes = graph.node("pump").meshes
    assert len(meshes) == 1
    mesh, material = meshes[0]
    assert np.allclose(mesh.bounds, [-15.0, 15.0, -15.0, 15.0, 0.0, 30.0], atol=0.01)
    # GLB không có tên vật liệu: dùng vật liệu mặc định của bộ phận.
    assert material == "steel_black_oxide"


def test_model_source_applies_offset_and_rotation(tmp_path: Path) -> None:
    """offset_mm và rotation_deg của model_source được áp lên mô hình."""
    glb = tmp_path / "pump.glb"
    _export_box_glb(glb)
    layout = _layout_with_pump(
        {"file": str(glb), "offset_mm": [0.0, 0.0, 10.0], "rotation_deg": [0.0, 0.0, 90.0]}
    )
    graph = build_scene(layout)
    mesh, _material = graph.node("pump").meshes[0]
    # Xoay 90° quanh Z đổi chỗ X/Y, rồi dịch lên 10 mm.
    assert np.allclose(mesh.bounds, [-15.0, 15.0, -15.0, 15.0, 10.0, 40.0], atol=0.01)


def test_model_source_material_override(tmp_path: Path) -> None:
    """material_override thắng vật liệu của GLB và vật liệu mặc định."""
    glb = tmp_path / "pump.glb"
    _export_box_glb(glb)
    layout = _layout_with_pump({"file": str(glb), "material_override": "aluminum_raw"})
    graph = build_scene(layout)
    _mesh, material = graph.node("pump").meshes[0]
    assert material == "aluminum_raw"


def test_model_source_missing_file_raises() -> None:
    """File mô hình không tồn tại thì báo lỗi rõ ràng."""
    layout = _layout_with_pump({"file": "khong_ton_tai.glb"})
    with pytest.raises(FileNotFoundError):
        build_scene(layout)


@pytest.mark.skipif(not TOOL_PUMP.exists(), reason="chưa sinh mô hình tools/pnp_models")
def test_tool_glb_replaces_pump_with_its_materials() -> None:
    """GLB thật của tools/pnp_models nạp được và giữ vật liệu từng phần."""
    layout = _layout_with_pump({"file": "auxiliary/vacuum_pump.glb"})
    graph = build_scene(layout)
    meshes = graph.node("pump").meshes
    assert len(meshes) >= 2
    materials = {material for _mesh, material in meshes}
    assert "plastic_black" in materials
    assert "aluminum_anodized" in materials
    for mesh, _material in meshes:
        assert mesh.n_points > 0
