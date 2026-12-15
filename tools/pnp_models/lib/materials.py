"""Bảng vật liệu dùng chung với SimLab (mục 4 của đặc tả mô hình).

Tên vật liệu phải khớp đúng bảng trong đặc tả để SimLab nhận ra và có thể
ghi đè bằng material_override trong layout.
"""
from __future__ import annotations

from dataclasses import dataclass

from trimesh.visual.material import PBRMaterial


@dataclass(frozen=True)
class MaterialDef:
    """Một vật liệu PBR: màu RGBA, metallic, roughness, phát sáng nếu có."""

    name: str
    color: tuple[float, float, float, float]
    metallic: float
    roughness: float
    emissive: tuple[float, float, float] | None = None


MATERIALS: dict[str, MaterialDef] = {
    "aluminum_anodized": MaterialDef(
        "aluminum_anodized", (0.78, 0.80, 0.83, 1.0), 0.9, 0.45
    ),
    "aluminum_raw": MaterialDef("aluminum_raw", (0.85, 0.86, 0.87, 1.0), 1.0, 0.30),
    "steel_ground": MaterialDef("steel_ground", (0.80, 0.81, 0.83, 1.0), 1.0, 0.18),
    "steel_black_oxide": MaterialDef(
        "steel_black_oxide", (0.12, 0.12, 0.13, 1.0), 0.7, 0.45
    ),
    "plastic_black": MaterialDef("plastic_black", (0.04, 0.04, 0.045, 1.0), 0.0, 0.55),
    "plastic_print": MaterialDef("plastic_print", (0.90, 0.45, 0.10, 1.0), 0.0, 0.65),
    "fr4_green_mask": MaterialDef("fr4_green_mask", (0.05, 0.35, 0.15, 1.0), 0.0, 0.40),
    "copper_hasl": MaterialDef("copper_hasl", (0.80, 0.80, 0.78, 1.0), 1.0, 0.30),
    "ceramic_body": MaterialDef("ceramic_body", (0.55, 0.45, 0.33, 1.0), 0.0, 0.50),
    "nickel_terminal": MaterialDef(
        "nickel_terminal", (0.82, 0.82, 0.80, 1.0), 1.0, 0.35
    ),
    "glass_clear": MaterialDef("glass_clear", (0.85, 0.92, 1.00, 0.25), 0.0, 0.05),
    "rubber_black": MaterialDef("rubber_black", (0.03, 0.03, 0.03, 1.0), 0.0, 0.90),
}

# Vật liệu phụ được phép thêm; ghi vào extra_materials trong manifest để SimLab bổ sung.
EXTRA_MATERIALS: dict[str, MaterialDef] = {
    "led_white": MaterialDef(
        "led_white", (1.0, 1.0, 1.0, 1.0), 0.0, 0.30, emissive=(1.0, 1.0, 1.0)
    ),
    "led_red": MaterialDef(
        "led_red", (1.0, 0.1, 0.1, 1.0), 0.0, 0.30, emissive=(1.0, 0.1, 0.1)
    ),
    "led_green": MaterialDef(
        "led_green", (0.1, 1.0, 0.2, 1.0), 0.0, 0.30, emissive=(0.1, 1.0, 0.2)
    ),
    "label_white": MaterialDef("label_white", (0.95, 0.95, 0.95, 1.0), 0.0, 0.60),
    "brass": MaterialDef("brass", (0.85, 0.70, 0.35, 1.0), 1.0, 0.35),
    "helper_red": MaterialDef("helper_red", (0.90, 0.15, 0.15, 1.0), 0.0, 0.60),
    "helper_green": MaterialDef("helper_green", (0.15, 0.80, 0.25, 1.0), 0.0, 0.60),
    "helper_blue": MaterialDef("helper_blue", (0.15, 0.35, 0.90, 1.0), 0.0, 0.60),
}

ALL_MATERIALS: dict[str, MaterialDef] = {**MATERIALS, **EXTRA_MATERIALS}


def get_material(name: str) -> MaterialDef:
    """Trả về định nghĩa vật liệu theo tên; lỗi nếu không có trong bảng."""
    try:
        return ALL_MATERIALS[name]
    except KeyError:
        raise KeyError(f"unknown material {name!r}") from None


def pbr_material(name: str) -> PBRMaterial:
    """Tạo vật liệu PBR cho GLB từ tên trong bảng."""
    definition = get_material(name)
    kwargs: dict[str, object] = {
        "name": definition.name,
        "baseColorFactor": list(definition.color),
        "metallicFactor": definition.metallic,
        "roughnessFactor": definition.roughness,
    }
    if definition.emissive is not None:
        kwargs["emissiveFactor"] = list(definition.emissive)
    if definition.color[3] < 1.0:
        kwargs["alphaMode"] = "BLEND"
    return PBRMaterial(**kwargs)  # type: ignore[arg-type]


def color_of(name: str) -> tuple[float, float, float, float]:
    """Màu RGBA của vật liệu, dùng cho ảnh preview."""
    return get_material(name).color
