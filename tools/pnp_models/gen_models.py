#!/usr/bin/env python3
"""CLI sinh bộ mô hình 3D máy PNP cho MS PnP SimLab.

Cách dùng (chạy từ gốc dự án):
    python tools/pnp_models/gen_models.py --group G0 --check --preview --zip
    python tools/pnp_models/gen_models.py --only helper/calib_axes
    python tools/pnp_models/gen_models.py --group G0 --lod chuan
    python tools/pnp_models/gen_models.py --group G0 --check --gltf-std
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml

from tools.pnp_models.lib import checks, export, preview
from tools.pnp_models.parts import (
    assembly,
    auxiliary,
    feeder,
    fixture,
    frame,
    head,
    helper,
    motion,
    vision,
)

CONFIG_PATH = Path(__file__).resolve().parent / "config" / "pnp_models_config.yaml"

GroupBuilder = Callable[[dict[str, Any]], list[export.ModelSpec]]


def build_g6(cfg: dict[str, Any]) -> list[export.ModelSpec]:
    """Đợt G6 gồm cả fixture và auxiliary."""
    return fixture.build_all(cfg) + auxiliary.build_all(cfg)


GROUP_BUILDERS: dict[str, GroupBuilder] = {
    "G0": helper.build_all,
    "G1": frame.build_all,
    "G2": motion.build_all,
    "G3": head.build_all,
    "G4": vision.build_all,
    "G5": feeder.build_all,
    "G6": build_g6,
    "G7": assembly.build_all,
}

GROUP_PREFIX = {
    "helper/": "G0",
    "frame/": "G1",
    "motion/": "G2",
    "head/": "G3",
    "vision/": "G4",
    "feeder/": "G5",
    "fixture/": "G6",
    "auxiliary/": "G6",
    "preview/": "G7",
}

VERSION_MODULES = (
    ("numpy", "numpy"),
    ("trimesh", "trimesh"),
    ("shapely", "shapely"),
    ("mapbox_earcut", "mapbox-earcut"),
    ("manifold3d", "manifold3d"),
    ("yaml", "PyYAML"),
    ("matplotlib", "matplotlib"),
    ("pyvista", "pyvista"),
)


def print_versions() -> None:
    """In phiên bản các thư viện có trong môi trường (yêu cầu đầu G0)."""
    from importlib.metadata import PackageNotFoundError, version

    print("Thư viện trong môi trường:")
    for module_name, package_name in VERSION_MODULES:
        try:
            print(f"  {module_name}: {version(package_name)}")
        except PackageNotFoundError:
            print(f"  {module_name}: không có")


def load_config() -> dict[str, Any]:
    """Đọc file cấu hình YAML."""
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


def select_models(
    group: str | None, only: str | None
) -> tuple[str, list[export.ModelSpec]]:
    """Chọn mô hình theo đợt hoặc theo id; trả về (đợt, danh sách đặc tả)."""
    config = load_config()
    if only is not None:
        prefix = only.split("/")[0] + "/"
        resolved = GROUP_PREFIX.get(prefix)
        if resolved is None:
            raise SystemExit(f"Không rõ đợt của mô hình {only!r}")
        specs = [spec for spec in GROUP_BUILDERS[resolved](config) if spec.id == only]
        if not specs:
            raise SystemExit(f"Không có mô hình {only!r} trong đợt {resolved}")
        return resolved, specs
    if group is not None:
        if group == "ALL":
            specs: list[export.ModelSpec] = []
            for builder in GROUP_BUILDERS.values():
                specs.extend(builder(config))
            return "ALL", specs
        builder = GROUP_BUILDERS.get(group)
        if builder is None:
            raise SystemExit(f"Đợt {group!r} chưa có trong registry")
        return group, builder(config)
    raise SystemExit("Cần --group hoặc --only")


def parse_lods(value: str) -> tuple[str, ...]:
    """Đọc danh sách mức chi tiết: chuan,hd."""
    lods = tuple(item.strip() for item in value.split(",") if item.strip())
    unknown = [item for item in lods if item not in ("chuan", "hd")]
    if unknown or not lods:
        raise SystemExit(f"--lod không hợp lệ: {value!r} (dùng chuan,hd)")
    return lods


def make_zip(group: str) -> Path:
    """Đóng gói tools/pnp_models và assets/models thành một file zip."""
    zip_path = ROOT / f"pnp_models_{group}.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for folder in ("tools/pnp_models", "assets/models"):
            base = ROOT / folder
            for path in sorted(base.rglob("*")):
                if path.is_dir():
                    continue
                if "__pycache__" in path.parts:
                    continue
                archive.write(path, path.relative_to(ROOT).as_posix())
    return zip_path


def main(argv: list[str] | None = None) -> int:
    """Chạy CLI: sinh mô hình, kiểm tra, preview và đóng gói."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(
        prog="gen_models.py", description="Sinh bộ mô hình 3D PNP cho MS PnP SimLab"
    )
    parser.add_argument("--group", default=None, help="đợt cần sinh, ví dụ G0")
    parser.add_argument("--only", default=None, help="chỉ sinh một mô hình theo id")
    parser.add_argument(
        "--lod", default="chuan,hd", help="mức chi tiết cần xuất: chuan,hd"
    )
    parser.add_argument("--check", action="store_true", help="chạy kiểm tra tự động")
    parser.add_argument("--preview", action="store_true", help="sinh ảnh preview")
    parser.add_argument(
        "--gltf-std", action="store_true", help="ghi thêm bản glTF chuẩn (mét, Y lên)"
    )
    parser.add_argument("--zip", action="store_true", help="đóng gói zip cuối đợt")
    parser.add_argument(
        "--overlap", action="store_true", help="kiểm tra chồng lấn cụm cố định và cụm chuyển động"
    )
    args = parser.parse_args(argv)

    print_versions()
    config = load_config()
    project = config["project"]
    output_dir = ROOT / project["output_dir"]
    preview_dir = ROOT / project["preview_dir"]
    gltf_std_dir = ROOT / project["gltf_std_dir"] if args.gltf_std else None
    lods = parse_lods(args.lod)

    group, specs = select_models(args.group, args.only)
    # Chỉ kiểm tra chồng lấn thì không xuất mô hình, tránh ghi đè manifest.
    do_export = not (args.overlap and not (args.check or args.preview or args.zip))
    if do_export:
        print(f"\nSinh {len(specs)} mô hình (đợt {group}, LOD {','.join(lods)}):")

        entries: list[dict[str, Any]] = []
        for spec in specs:
            stats = export.export_model(spec, output_dir, lods, gltf_std_dir)
            entries.append(export.manifest_entry(spec, stats))
            files = ", ".join(str(value) for value in stats["files"].values())
            print(
                f"  {spec.id}: {stats['tam_giac']['chuan']} tam giác Chuẩn, "
                f"{stats['tam_giac']['hd']} Chi tiết -> {files}"
            )

        export.write_manifest(entries, ROOT / project["manifest"])
        export.write_layout_snippet(entries, ROOT / project["layout_snippet"])
        print(f"  manifest: {project['manifest']}")
        print(f"  layout snippet: {project['layout_snippet']}")

    if args.preview:
        print("\nẢnh preview:")
        for spec in specs:
            path = preview.render_preview(spec, preview_dir)
            print(f"  {path.relative_to(ROOT)}")
        sheet = preview.contact_sheet(specs, preview_dir, group)
        print(f"  {sheet.relative_to(ROOT)}")

    exit_code = 0
    if args.overlap:
        print("\nKiểm tra chồng lấn (cụm đầu máy vs cụm cố định):")
        rows = assembly.overlap_report(config)
        if not rows:
            print("  Không có chồng lấn.")
        else:
            for row in rows:
                print(
                    f"  {row['vi_tri']:>18} | {row['z']:>6} | {row['co_dinh']:>16} | "
                    f"{row['the_tich_mm3']:.1f} mm3"
                )
    if args.check:
        print("\nKiểm tra tự động:")
        results: list[checks.CheckResult] = []
        for spec in specs:
            results.extend(checks.run_checks(spec, output_dir))
        if not checks.print_results(results):
            exit_code = 1
        else:
            print("  Tất cả kiểm tra ĐẠT.")

    if args.zip:
        zip_path = make_zip(group)
        print(f"\nZip: {zip_path}")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
