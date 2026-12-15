"""Ảnh preview: một ảnh iso cho mỗi mô hình và contact sheet của cả đợt.

Ưu tiên pyvista (giống cách SimLab đọc file); không có pyvista thì dùng
matplotlib để vẫn có ảnh.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from tools.pnp_models.lib import materials
from tools.pnp_models.lib.export import ModelSpec

BACKGROUND = "#d9dde2"


def _pyvista_preview(spec: ModelSpec, path: Path) -> bool:
    try:
        import pyvista as pv
    except ImportError:
        return False
    try:
        plotter = pv.Plotter(off_screen=True, window_size=(900, 700))
        plotter.set_background(BACKGROUND)
        for part in spec.standard:
            mesh = pv.PolyData.from_regular_faces(
                np.asarray(part.mesh.vertices), np.asarray(part.mesh.faces)
            )
            color = materials.color_of(part.material)
            plotter.add_mesh(
                mesh,
                color=color[:3],
                opacity=color[3],
                smooth_shading=True,
                specular=0.4,
            )
        bounds = np.array(spec.expected_bbox)
        center = (bounds[0] + bounds[1]) / 2.0
        size = float(np.max(bounds[1] - bounds[0]))
        plotter.camera_position = "iso"
        plotter.reset_camera()
        plotter.camera.zoom(0.85)
        plotter.camera.focal_point = tuple(center)
        axis_length = max(size * 0.35, 8.0)
        for direction, color in (
            ((1.0, 0.0, 0.0), "red"),
            ((0.0, 1.0, 0.0), "green"),
            ((0.0, 0.0, 1.0), "blue"),
        ):
            plotter.add_mesh(
                pv.Arrow(start=(0.0, 0.0, 0.0), direction=direction, scale=axis_length),
                color=color,
            )
        bbox_text = (
            f"{spec.id}\n"
            f"bbox {np.round(bounds[0], 1).tolist()} → {np.round(bounds[1], 1).tolist()} mm"
        )
        plotter.add_text(bbox_text, position="upper_left", font_size=10, color="black")
        path.parent.mkdir(parents=True, exist_ok=True)
        plotter.screenshot(str(path))
        plotter.close()
        return True
    except Exception:  # noqa: BLE001 - preview lỗi không được chặn sinh mô hình
        return False


def _matplotlib_preview(spec: ModelSpec, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    figure = plt.figure(figsize=(9, 7), facecolor=BACKGROUND)
    axes = figure.add_subplot(111, projection="3d", facecolor=BACKGROUND)
    for part in spec.standard:
        vertices = np.asarray(part.mesh.vertices)
        faces = np.asarray(part.mesh.faces)
        triangles = vertices[faces]
        color = materials.color_of(part.material)
        collection = Poly3DCollection(
            triangles, facecolor=color[:3], edgecolor="none", alpha=color[3]
        )
        axes.add_collection3d(collection)
    bounds = np.array(spec.expected_bbox)
    center = (bounds[0] + bounds[1]) / 2.0
    size = float(np.max(bounds[1] - bounds[0]))
    axes.set_xlim(center[0] - size, center[0] + size)
    axes.set_ylim(center[1] - size, center[1] + size)
    axes.set_zlim(center[2] - size, center[2] + size)
    axes.set_box_aspect((1, 1, 1))
    axes.view_init(elev=28, azim=-50)
    axes.set_xlabel("X (mm)")
    axes.set_ylabel("Y (mm)")
    axes.set_zlabel("Z (mm)")
    axes.set_title(
        f"{spec.id}\nbbox {np.round(bounds[0], 1).tolist()} → "
        f"{np.round(bounds[1], 1).tolist()} mm",
        fontsize=10,
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=110, facecolor=BACKGROUND)
    plt.close(figure)


def render_preview(spec: ModelSpec, preview_dir: Path) -> Path:
    """Sinh ảnh preview cho một mô hình; trả về đường dẫn ảnh."""
    path = preview_dir / f"{spec.id}.png"
    if not _pyvista_preview(spec, path):
        _matplotlib_preview(spec, path)
    return path


def contact_sheet(specs: list[ModelSpec], preview_dir: Path, group: str) -> Path:
    """Ghép ảnh preview của cả đợt thành một contact sheet."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.image as mpimg
    import matplotlib.pyplot as plt

    columns = min(3, max(len(specs), 1))
    rows = int(np.ceil(len(specs) / columns))
    figure, axes_list = plt.subplots(
        rows, columns, figsize=(5.2 * columns, 4.2 * rows), facecolor=BACKGROUND
    )
    axes_flat = np.atleast_1d(axes_list).ravel()
    for axes, spec in zip(axes_flat, specs):
        image_path = preview_dir / f"{spec.id}.png"
        if image_path.exists():
            axes.imshow(mpimg.imread(image_path))
        axes.set_title(spec.id, fontsize=10)
        axes.axis("off")
    for axes in axes_flat[len(specs):]:
        axes.axis("off")
    figure.suptitle(f"MS PnP SimLab — bộ mô hình đợt {group}", fontsize=13, y=0.995)
    figure.tight_layout(rect=(0.0, 0.0, 1.0, 0.97))
    path = preview_dir / f"contact_sheet_{group}.png"
    figure.savefig(path, dpi=110, facecolor=BACKGROUND)
    plt.close(figure)
    return path
