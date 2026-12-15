"""PBR material table for the 3D view.

Every material is a named :class:`Material` with colour (0..1 RGB), metallic,
roughness and opacity. ``material_kwargs`` turns a name into keyword arguments
for ``pyvista.Plotter.add_mesh(..., pbr=True)``.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Material:
    """One physically based material."""

    name: str
    color: tuple[float, float, float]
    metallic: float
    roughness: float
    opacity: float = 1.0


MATERIALS: dict[str, Material] = {
    "aluminum_anodized": Material(
        "aluminum_anodized", (0.62, 0.64, 0.67), metallic=0.90, roughness=0.35
    ),
    "aluminum_raw": Material(
        "aluminum_raw", (0.78, 0.79, 0.80), metallic=1.00, roughness=0.45
    ),
    "steel_ground": Material(
        "steel_ground", (0.70, 0.71, 0.73), metallic=1.00, roughness=0.15
    ),
    "steel_black_oxide": Material(
        "steel_black_oxide", (0.10, 0.10, 0.11), metallic=0.80, roughness=0.40
    ),
    "plastic_black": Material(
        "plastic_black", (0.05, 0.05, 0.06), metallic=0.00, roughness=0.65
    ),
    "plastic_print": Material(
        "plastic_print", (0.85, 0.35, 0.10), metallic=0.00, roughness=0.55
    ),
    "fr4_green_mask": Material(
        "fr4_green_mask", (0.05, 0.30, 0.12), metallic=0.00, roughness=0.55
    ),
    "copper_hasl": Material(
        "copper_hasl", (0.72, 0.45, 0.20), metallic=1.00, roughness=0.30
    ),
    "ceramic_body": Material(
        "ceramic_body", (0.85, 0.82, 0.72), metallic=0.00, roughness=0.60
    ),
    "nickel_terminal": Material(
        "nickel_terminal", (0.75, 0.76, 0.78), metallic=1.00, roughness=0.25
    ),
    "glass_clear": Material(
        "glass_clear", (0.85, 0.92, 0.95), metallic=0.00, roughness=0.05, opacity=0.25
    ),
    "rubber_black": Material(
        "rubber_black", (0.03, 0.03, 0.03), metallic=0.00, roughness=0.95
    ),
    # Vật liệu phụ của bộ mô hình tools/pnp_models (đặc tả mục 4).
    "brass": Material("brass", (0.85, 0.65, 0.30), metallic=1.00, roughness=0.35),
    "led_white": Material("led_white", (1.00, 1.00, 1.00), metallic=0.00, roughness=0.30),
    "led_red": Material("led_red", (1.00, 0.10, 0.10), metallic=0.00, roughness=0.30),
    "led_green": Material("led_green", (0.10, 1.00, 0.20), metallic=0.00, roughness=0.30),
    "label_white": Material("label_white", (0.95, 0.95, 0.95), metallic=0.00, roughness=0.50),
    "helper_red": Material("helper_red", (0.90, 0.10, 0.10), metallic=0.00, roughness=0.60),
    "helper_green": Material("helper_green", (0.10, 0.80, 0.10), metallic=0.00, roughness=0.60),
    "helper_blue": Material("helper_blue", (0.10, 0.20, 0.90), metallic=0.00, roughness=0.60),
}


def get_material(name: str) -> Material:
    """Return the material with the given name."""
    try:
        return MATERIALS[name]
    except KeyError:
        raise KeyError(f"unknown material {name!r}") from None


def plastic_print(color: tuple[float, float, float]) -> Material:
    """A printable plastic in a custom colour (0..1 RGB)."""
    return Material("plastic_print", color, metallic=0.0, roughness=0.55)


def material_kwargs(name: str) -> dict[str, object]:
    """Keyword arguments for ``pyvista.Plotter.add_mesh`` with PBR enabled."""
    material = get_material(name)
    kwargs: dict[str, object] = {
        "color": material.color,
        "pbr": True,
        "metallic": material.metallic,
        "roughness": material.roughness,
    }
    if material.opacity < 1.0:
        kwargs["opacity"] = material.opacity
    return kwargs
