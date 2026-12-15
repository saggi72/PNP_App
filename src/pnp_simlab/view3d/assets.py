"""Load real CAD models (STL/OBJ/PLY/GLB/VRML) with caching and transforms.

Files live in ``assets/models/`` unless an absolute path is given. A model is
read once per (path, modification time); every :meth:`ModelCache.load` returns
a transformed copy so callers may move it freely.

GLB files written by the model tool (trimesh) keep their material names per
node; :meth:`ModelCache.load_parts` returns one ``(mesh, material)`` pair per
node so the 3D view can show the original materials. Files exported by VTK's
``export_gltf`` carry a bogus axis-permutation node matrix, so the loader
undoes it with a 90° Z rotation; every other exporter reads correctly as-is.
"""
from __future__ import annotations

import json
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import numpy as np
import pyvista as pv

DEFAULT_MODELS_DIR = Path(__file__).resolve().parents[3] / "assets" / "models"
BBOX_WARNING_TOLERANCE = 0.05
GLTF_SUFFIXES = {".glb", ".gltf"}
VTK_GENERATOR = "VTK"


@dataclass(frozen=True)
class ModelSource:
    """Where a part's mesh comes from and how to place it."""

    file: str
    scale: float = 1.0
    offset_mm: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    material_override: str | None = None


def _gltf_document(path: Path) -> dict[str, Any] | None:
    """Parsed glTF JSON of a .glb (binary) or .gltf (JSON) file, or None."""
    try:
        data = path.read_bytes()
        if data[:4] == b"glTF":
            chunk_length, _ = struct.unpack("<II", data[12:20])
            return cast(dict[str, Any], json.loads(data[20 : 20 + chunk_length]))
        return cast(dict[str, Any], json.loads(data.decode("utf-8")))
    except (OSError, ValueError, struct.error):
        return None


def _gltf_generator(path: Path) -> str | None:
    """The ``asset.generator`` string of a glTF file, or None."""
    document = _gltf_document(path)
    if document is None:
        return None
    generator = document.get("asset", {}).get("generator")
    return generator if isinstance(generator, str) else None


def _needs_axis_fix(path: Path) -> bool:
    """True for VTK-exported glTF files, whose node matrix permutes the axes."""
    generator = _gltf_generator(path)
    return generator is not None and generator.strip().upper() == VTK_GENERATOR


def _gltf_node_materials(path: Path) -> list[str | None]:
    """Material name of every root glTF node, in file order."""
    document = _gltf_document(path)
    if document is None:
        return []
    materials = [item.get("name") for item in document.get("materials", [])]
    meshes = document.get("meshes", [])
    nodes = document.get("nodes", [])
    scenes = document.get("scenes", [])
    if scenes:
        scene_index = document.get("scene", 0)
        root_nodes = scenes[scene_index].get("nodes", [])
    else:
        root_nodes = list(range(len(nodes)))
    names: list[str | None] = []
    for node_index in root_nodes:
        node = nodes[node_index]
        mesh_index = node.get("mesh")
        if mesh_index is None:
            names.append(None)
            continue
        primitives = meshes[mesh_index].get("primitives", [])
        material_index = primitives[0].get("material") if primitives else None
        names.append(materials[material_index] if material_index is not None else None)
    return names


def _first_mesh(block: object) -> pv.PolyData | None:
    """Unwrap nested MultiBlocks down to the first PolyData."""
    while isinstance(block, pv.MultiBlock):
        if block.n_blocks == 0:
            return None
        block = block[0]
    return block if isinstance(block, pv.PolyData) else None


class ModelCache:
    """Reads model files once per (path, mtime) and applies transforms."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root is not None else DEFAULT_MODELS_DIR
        self._cache: dict[tuple[str, int], list[tuple[pv.PolyData, str | None]]] = {}

    def resolve(self, file: str) -> Path:
        """Absolute path of a model file, relative to the models directory."""
        path = Path(file)
        if not path.is_absolute():
            path = self.root / path
        return path

    def load(self, source: ModelSource) -> pv.PolyData:
        """Load, transform and return a copy of the model as one mesh."""
        parts = self.load_parts(source)
        meshes = [mesh for mesh, _material in parts]
        if len(meshes) == 1:
            return meshes[0]
        return cast(pv.PolyData, meshes[0].merge(meshes[1:]))

    def load_parts(self, source: ModelSource) -> list[tuple[pv.PolyData, str | None]]:
        """Load a model as ``(mesh, material name)`` parts with transforms applied.

        GLB files keep one part per root node with its material name; other
        formats return a single part with ``None`` as the material.
        """
        path = self.resolve(source.file)
        if not path.exists():
            raise FileNotFoundError(path)
        key = (str(path), path.stat().st_mtime_ns)
        parts = self._cache.get(key)
        if parts is None:
            parts = self._read_parts(path)
            self._cache[key] = parts
        result: list[tuple[pv.PolyData, str | None]] = []
        for mesh, material in parts:
            copy = mesh.copy()
            self._apply_transforms(copy, path, source)
            result.append((copy, material))
        return result

    def _read_parts(self, path: Path) -> list[tuple[pv.PolyData, str | None]]:
        """Read the file once into untransformed parts."""
        loaded = pv.read(path)
        if path.suffix.lower() in GLTF_SUFFIXES and isinstance(loaded, pv.MultiBlock):
            materials = _gltf_node_materials(path)
            if len(materials) == loaded.n_blocks:
                parts: list[tuple[pv.PolyData, str | None]] = []
                for index, material in enumerate(materials):
                    mesh = _first_mesh(loaded[index])
                    if mesh is not None:
                        parts.append((mesh, material))
                if parts:
                    return parts
        if isinstance(loaded, pv.MultiBlock):
            loaded = loaded.combine()
        return [(cast(pv.PolyData, loaded), None)]

    def _apply_transforms(self, mesh: pv.PolyData, path: Path, source: ModelSource) -> None:
        """Scale, rotate and translate a mesh copy in place."""
        if path.suffix.lower() in GLTF_SUFFIXES and _needs_axis_fix(path):
            mesh.rotate_z(90.0, inplace=True)
        if source.scale != 1.0:
            mesh.scale(source.scale, inplace=True)
        rot_x, rot_y, rot_z = source.rotation_deg
        if rot_x:
            mesh.rotate_x(rot_x, inplace=True)
        if rot_y:
            mesh.rotate_y(rot_y, inplace=True)
        if rot_z:
            mesh.rotate_z(rot_z, inplace=True)
        mesh.translate(source.offset_mm, inplace=True)

    def clear(self) -> None:
        """Drop every cached mesh."""
        self._cache.clear()

    def __len__(self) -> int:
        return len(self._cache)


def bounds_warning(
    mesh: pv.PolyData,
    expected_size_mm: tuple[float, float, float],
    tolerance: float = BBOX_WARNING_TOLERANCE,
) -> str | None:
    """Warning text when the mesh bounding box deviates more than ``tolerance``."""
    size = np.array(mesh.bounds[1::2]) - np.array(mesh.bounds[0::2])
    expected = np.array(expected_size_mm, dtype=float)
    if np.any(expected <= 0.0):
        return None
    deviation = np.abs(size - expected) / expected
    if np.any(deviation > tolerance):
        return (
            f"model bounding box {tuple(np.round(size, 2))} deviates from layout "
            f"{tuple(np.round(expected, 2))} by more than {tolerance:.0%}"
        )
    return None
