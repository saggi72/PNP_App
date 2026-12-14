"""Tests of the PBR material table."""
from __future__ import annotations

import pytest

from pnp_simlab.view3d.materials import (
    MATERIALS,
    get_material,
    material_kwargs,
    plastic_print,
)

REQUIRED = {
    "aluminum_anodized",
    "aluminum_raw",
    "steel_ground",
    "steel_black_oxide",
    "plastic_black",
    "plastic_print",
    "fr4_green_mask",
    "copper_hasl",
    "ceramic_body",
    "nickel_terminal",
    "glass_clear",
    "rubber_black",
}


def test_all_required_materials_exist() -> None:
    assert REQUIRED <= set(MATERIALS)


def test_material_values_are_in_range() -> None:
    for material in MATERIALS.values():
        assert len(material.color) == 3
        assert all(0.0 <= channel <= 1.0 for channel in material.color)
        assert 0.0 <= material.metallic <= 1.0
        assert 0.0 <= material.roughness <= 1.0
        assert 0.0 < material.opacity <= 1.0


def test_glass_is_transparent() -> None:
    assert get_material("glass_clear").opacity < 1.0


def test_plastic_print_custom_colour() -> None:
    material = plastic_print((0.1, 0.2, 0.3))
    assert material.color == (0.1, 0.2, 0.3)
    assert material.metallic == 0.0


def test_material_kwargs_for_pyvista() -> None:
    kwargs = material_kwargs("aluminum_anodized")
    assert kwargs["pbr"] is True
    assert kwargs["metallic"] == pytest.approx(0.9)
    assert "opacity" not in kwargs
    assert material_kwargs("glass_clear")["opacity"] == pytest.approx(0.25)


def test_unknown_material_raises() -> None:
    with pytest.raises(KeyError):
        get_material("unobtainium")
