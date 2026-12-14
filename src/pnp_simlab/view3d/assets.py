"""Load real CAD models (STL/OBJ/PLY/GLB/VRML) with caching and transforms.

Files live in ``assets/models/`` unless an absolute path is given. A model is
read once per (path, modification time); every :meth:`ModelCache.load` returns
a transformed copy so callers may move it freely.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pyvista as pv

DEFAULT_MODELS_DIR = Path(__file__).resolve().parents[3] / "assets" / "models"
BBOX_WARNING_TOLERANCE = 0.05
GLTF_SUFFIXES = {".glb", ".gltf"}


@dataclass(frozen=True)
class ModelSource:
    """Where a part's mesh comes from and how to place it."""

    file: str
    scale: float = 1.0
    offset_mm: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    material_override: str | None = None


class ModelCache:
    """Reads model files once per (path, mtime) and applies transforms."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = Path(root) if root is not None else DEFAULT_MODELS_DIR
        self._cache: dict[tuple[str, int], pv.PolyData] = {}

    def resolve(self, file: str) -> Path:
        """Absolute path of a model file, relative to the models directory."""
        path = Path(file)
        if not path.is_absolute():
            path = self.root / path
        return path

    def load(self, source: ModelSource) -> pv.PolyData:
        """Load, transform and return a copy of the model mesh."""
        path = self.resolve(source.file)
        if not path.exists():
            raise FileNotFoundError(path)
        key = (str(path), path.stat().st_mtime_ns)
        mesh = self._cache.get(key)
        if mesh is None:
            loaded = pv.read(path)
            if isinstance(loaded, pv.MultiBlock):
                loaded = loaded.combine()
            mesh = loaded
            self._cache[key] = mesh
        result = mesh.copy()
        # ASSUMPTION: VTK's glTF reader returns the mesh with X and Y swapped
        # relative to the Z-up machine frame; rotate 90° around Z to restore it.
        if path.suffix.lower() in GLTF_SUFFIXES:
            result.rotate_z(90.0, inplace=True)
        if source.scale != 1.0:
            result.scale(source.scale, inplace=True)
        rot_x, rot_y, rot_z = source.rotation_deg
        if rot_x:
            result.rotate_x(rot_x, inplace=True)
        if rot_y:
            result.rotate_y(rot_y, inplace=True)
        if rot_z:
            result.rotate_z(rot_z, inplace=True)
        result.translate(source.offset_mm, inplace=True)
        return result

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
