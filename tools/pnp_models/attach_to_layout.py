"""Gắn mô hình GLB của tools/pnp_models vào một layout SimLab có sẵn.

Chạy: python tools/pnp_models/attach_to_layout.py simlab_layouts/co_ban_2_nozzle.yaml
      python tools/pnp_models/attach_to_layout.py <layout.yaml> --out <layout_glb.yaml>

Mỗi bộ phận được ánh xạ sang mô hình dựng sẵn theo kind (và theo bề rộng băng
với feeder). Bộ phận chưa có mô hình tương ứng giữ nguyên hình thủ tục.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml

MODELS_DIR = ROOT / "assets" / "models"

# kind -> file GLB tương ứng trong assets/models.
KIND_MODELS = {
    "camera_top": "vision/cam_top.glb",
    "camera_bottom": "vision/cam_bottom.glb",
    "feeder_rail": "feeder/feeder_bank.glb",
    "strip_feeder": "feeder/strip_feeder.glb",
    "ic_tray": "feeder/tray_jedec.glb",
    "pcb_table": "fixture/pcb_clamp_table.glb",
    "nozzle_changer": "auxiliary/nozzle_changer_6.glb",
    "reject_bin": "auxiliary/reject_bin.glb",
    "vacuum_pump": "auxiliary/vacuum_pump.glb",
    "safety": "auxiliary/estop_button.glb",
}

# Bề rộng băng có mô hình feeder riêng.
TAPE_WIDTHS = (8, 12, 16, 24)


def model_for(component: dict) -> str | None:
    """File GLB cho một bộ phận, hoặc None khi chưa có mô hình tương ứng."""
    kind = component.get("kind")
    if kind == "tape_feeder":
        width = round(float(component.get("width_mm", 8)))
        if width in TAPE_WIDTHS:
            return f"feeder/feeder_elec_{width}.glb"
        return None
    return KIND_MODELS.get(kind)


def attach(layout_path: Path) -> tuple[dict, list[str], list[str]]:
    """Trả về (layout đã gắn model_source, danh sách id đã gắn, id bỏ qua)."""
    data = yaml.safe_load(layout_path.read_text(encoding="utf-8"))
    attached: list[str] = []
    skipped: list[str] = []
    for component in data.get("components", []):
        if "model_source" in component:
            continue
        file = model_for(component)
        if file is None:
            skipped.append(str(component.get("id")))
            continue
        if not (MODELS_DIR / file).exists():
            skipped.append(str(component.get("id")))
            continue
        component["model_source"] = {
            "file": file,
            "scale": 1.0,
            "offset_mm": [0.0, 0.0, 0.0],
            "rotation_deg": [0.0, 0.0, 0.0],
        }
        attached.append(str(component.get("id")))
    return data, attached, skipped


def main(argv: list[str] | None = None) -> int:
    """Chạy CLI: gắn mô hình và ghi layout mới."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = sys.argv[1:] if argv is None else argv
    if not args:
        print(__doc__)
        return 1
    layout_path = Path(args[0])
    if not layout_path.is_absolute():
        layout_path = ROOT / layout_path
    out_path = None
    if "--out" in args:
        out_path = Path(args[args.index("--out") + 1])
        if not out_path.is_absolute():
            out_path = ROOT / out_path
    else:
        out_path = layout_path.with_name(layout_path.stem + "_glb.yaml")

    data, attached, skipped = attach(layout_path)
    out_path.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8"
    )
    print(f"Đã gắn {len(attached)} bộ phận: {', '.join(attached) or '-'}")
    if skipped:
        print(f"Giữ hình thủ tục: {', '.join(skipped)}")
    print(f"Layout mới: {out_path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
