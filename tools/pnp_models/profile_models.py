"""Sinh bộ mô hình 3D + layout SimLab khớp một hồ sơ máy PnP.

Chạy (từ gốc dự án):
    python tools/pnp_models/profile_models.py --profile "Máy PnP thật"
    python tools/pnp_models/profile_models.py --profile-file may.yaml --out assets/models/may/x

Chỉ dùng trimesh (không cần shapely) để chạy được trong mọi môi trường của app:
khung (tấm đế + 4 trụ + ray Y + dầm X) theo kích thước khung và hành trình XY,
cụm đầu (khối + N nozzle theo offset), dàn feeder theo số feeder. Layout sinh ra
gắn khung vào ``work_area`` và dàn feeder vào ``feeder_rail`` qua ``model_source``.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
for extra in (ROOT, ROOT / "src"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import numpy as np
import trimesh

from pnp_simlab.model.components import (
    CameraBottom,
    CameraTop,
    FeederRail,
    Fiducial,
    Gantry,
    Head,
    ModelSourceSpec,
    NozzleTip,
    PcbTable,
    Safety,
    TapeFeeder,
    VacuumPump,
    WorkArea,
)
from pnp_simlab.model.layout import Layout
from pnp_studio.config.profile import MachineProfile
from pnp_studio.config.profile_store import ProfileStore, parse_profile, safe_file_stem
from tools.pnp_models.lib.export import ModelSpec, PartNode, export_model

MODELS_DIR = ROOT / "assets" / "models"
PROFILE_MODELS_DIR = "may"
DEFAULT_LAYOUT = ROOT / "simlab_layouts" / "may_pnp_moi.yaml"
PLATE_MM = 12.0
POST_MM = 40.0
FRAME_HEIGHT_MM = 80.0
RAIL_MM = 15.0
SLOT_PITCH_MM = 15.0


@dataclass(frozen=True)
class MachineSize:
    """Sizes read from a profile."""

    travel_x: float
    travel_y: float
    frame_x: float
    frame_y: float
    nozzle_offsets: tuple[tuple[float, float], ...]
    feeders: int


def machine_size(profile: MachineProfile) -> MachineSize:
    """Travel, frame size, nozzle offsets and feeder count of a profile."""
    axes = {axis.name: axis for axis in profile.axes}
    travel_x = axes["X"].max_mm - axes["X"].min_mm if "X" in axes else 400.0
    travel_y = axes["Y"].max_mm - axes["Y"].min_mm if "Y" in axes else 400.0
    frame_x = max(profile.frame.size_x_mm, travel_x + 2 * POST_MM)
    frame_y = max(profile.frame.size_y_mm, travel_y + 2 * POST_MM)
    offsets = tuple((n.offset_x_mm, n.offset_y_mm) for n in profile.nozzles[:4])
    return MachineSize(travel_x, travel_y, frame_x, frame_y, offsets, profile.frame.feeder_count)


def _box(size: tuple[float, float, float], center: tuple[float, float, float]) -> trimesh.Trimesh:
    mesh = trimesh.creation.box(extents=size)
    mesh.apply_translation(center)
    return mesh


def _cylinder(radius: float, height: float, center: tuple[float, float, float]) -> trimesh.Trimesh:
    mesh = trimesh.creation.cylinder(radius=radius, height=height, sections=24)
    mesh.apply_translation(center)
    return mesh


def _spec(model_id: str, name: str, parts: list[PartNode], params: dict[str, Any]) -> ModelSpec:
    merged = trimesh.util.concatenate([part.mesh for part in parts])
    low, high = merged.bounds
    return ModelSpec(
        id=model_id,
        ten=name,
        dot="P5",
        nhom="profile",
        kieu_goc="tam",
        goc="tâm khung, mặt bàn Z=0",
        truc="X phải, Y sau, Z lên",
        chuyen_dong="co_dinh",
        simlab_node=model_id.split("/")[-1],
        anchors={},
        vat_lieu=sorted({part.material for part in parts}),
        extra_materials=[],
        params=params,
        nguon_kich_thuoc="hồ sơ máy",
        assumptions=["Sinh tự động từ hồ sơ máy; hình khối đơn giản"],
        expected_bbox=(tuple(float(v) for v in low), tuple(float(v) for v in high)),  # type: ignore[arg-type]
        standard=parts,
        hd=parts,
    )


def frame_model(size: MachineSize) -> ModelSpec:
    """Tấm đế, 4 trụ góc, 2 ray Y theo hành trình, dầm X ở giữa."""
    fx, fy = size.frame_x, size.frame_y
    parts = [PartNode("base_plate", _box((fx, fy, PLATE_MM), (0, 0, -PLATE_MM / 2)), "aluminum_raw")]
    for sx in (-1, 1):
        for sy in (-1, 1):
            center = (sx * (fx / 2 - POST_MM / 2), sy * (fy / 2 - POST_MM / 2), FRAME_HEIGHT_MM / 2)
            parts.append(
                PartNode(f"post_{sx}_{sy}", _box((POST_MM, POST_MM, FRAME_HEIGHT_MM), center),
                         "aluminum_anodized")
            )
    rail_length = size.travel_y + 2 * POST_MM
    for sx in (-1, 1):
        x = sx * (fx / 2 - POST_MM / 2)
        parts.append(
            PartNode(f"rail_y_{sx}",
                     _box((RAIL_MM, rail_length, RAIL_MM), (x, 0, FRAME_HEIGHT_MM + RAIL_MM / 2)),
                     "steel_ground")
        )
    return _spec(
        f"{PROFILE_MODELS_DIR}/frame",
        "Khung máy theo hồ sơ",
        parts,
        {"frame_x_mm": fx, "frame_y_mm": fy, "travel_x_mm": size.travel_x,
         "travel_y_mm": size.travel_y},
    )


def head_model(size: MachineSize) -> ModelSpec:
    """Khối đầu máy và các nozzle theo offset của hồ sơ."""
    offsets = size.nozzle_offsets or ((0.0, 0.0),)
    xs = [x for x, _ in offsets]
    width = max(xs) - min(xs) + 40.0
    parts = [PartNode("head_block", _box((width, 50.0, 60.0), (float(np.mean(xs)), 0, 50.0)),
                      "aluminum_anodized")]
    for index, (x, y) in enumerate(offsets):
        parts.append(PartNode(f"nozzle_{index + 1}", _cylinder(3.0, 20.0, (x, y, 10.0)),
                              "steel_ground"))
    return _spec(f"{PROFILE_MODELS_DIR}/head", "Đầu máy theo hồ sơ", parts,
                 {"nozzles": len(offsets)})


def feeder_bank_model(size: MachineSize) -> ModelSpec:
    """Thanh gá feeder dài theo số feeder (ít nhất 1 slot)."""
    slots = max(size.feeders, 1)
    length = slots * SLOT_PITCH_MM
    parts = [PartNode("bank", _box((length, 40.0, 20.0), (length / 2, 20.0, 10.0)), "aluminum_anodized")]
    for slot in range(slots):
        parts.append(
            PartNode(f"slot_{slot}", _box((2.0, 38.0, 4.0), (slot * SLOT_PITCH_MM + 1.0, 20.0, 22.0)),
                     "plastic_black")
        )
    return _spec(f"{PROFILE_MODELS_DIR}/feeder_bank", "Dàn feeder theo hồ sơ", parts,
                 {"slots": slots})


def generate_models(profile: MachineProfile, out_dir: Path) -> dict[str, Path]:
    """Ghi GLB/STL của bộ mô hình vào ``out_dir``; trả về {tên: file GLB}."""
    size = machine_size(profile)
    files: dict[str, Path] = {}
    for spec in (frame_model(size), head_model(size), feeder_bank_model(size)):
        short = spec.id.split("/")[-1]
        flat = ModelSpec(**{**spec.__dict__, "id": short})
        export_model(flat, out_dir, ("chuan",))
        files[short] = out_dir / f"{short}.glb"
    return files


def _source(path: Path) -> ModelSourceSpec:
    try:
        file = path.resolve().relative_to(MODELS_DIR.resolve()).as_posix()
    except ValueError:
        file = str(path.resolve())
    return ModelSourceSpec(file=file)


def build_layout(profile: MachineProfile, files: dict[str, Path]) -> Layout:
    """Layout SimLab của máy: kích thước theo hồ sơ, khung và feeder dùng GLB vừa sinh."""
    size = machine_size(profile)
    slots = max(size.feeders, 1)
    nozzles = max(1, min(len(profile.nozzles), 4))
    head = Head(
        id="head",
        nozzle_count=nozzles,
        nozzle_offset_x_mm=[n.offset_x_mm for n in profile.nozzles[:nozzles]],
        nozzle_offset_y_mm=[n.offset_y_mm for n in profile.nozzles[:nozzles]],
    )
    rail_x = 30.0
    rail_y = size.travel_y - 60.0
    components: list[Any] = [
        WorkArea(id="area", size_x_mm=size.frame_x, size_y_mm=size.frame_y,
                 model_source=_source(files["frame"])),
        Gantry(id="gantry", travel_x_mm=size.travel_x, travel_y_mm=size.travel_y),
        head,
    ]
    components += [
        NozzleTip(id=f"tip{i + 1}", tip_type="503", location="head", nozzle_index=i)
        for i in range(nozzles)
    ]
    components += [
        CameraTop(id="cam_top", model_source=ModelSourceSpec(file="vision/cam_top.glb")),
        CameraBottom(
            id="cam_bottom",
            x_mm=profile.camera.bottom_x_mm or size.travel_x - 45.0,
            y_mm=profile.camera.bottom_y_mm or 50.0,
            model_source=ModelSourceSpec(file="vision/cam_bottom.glb"),
        ),
        FeederRail(id="rail", x_mm=rail_x, y_mm=rail_y, slot_count=slots,
                   model_source=_source(files["feeder_bank"])),
    ]
    components += [
        TapeFeeder(id=f"f{i + 1}", x_mm=rail_x + 10.0 + i * SLOT_PITCH_MM, y_mm=rail_y, slot=i,
                   rail_id="rail")
        for i in range(min(slots, 8))
    ]
    components += [
        PcbTable(id="table", x_mm=size.travel_x / 4, y_mm=size.travel_y / 4,
                 fiducials=[Fiducial(x_mm=10.0, y_mm=10.0), Fiducial(x_mm=190.0, y_mm=140.0)],
                 model_source=ModelSourceSpec(file="fixture/pcb_clamp_table.glb")),
        VacuumPump(id="pump"),
        Safety(id="safety"),
    ]
    return Layout(name=safe_file_stem(profile.name), seed=7, components=components)


def generate(
    profile: MachineProfile, out_dir: Path | None = None, layout_path: Path | None = None
) -> tuple[dict[str, Path], Path]:
    """Sinh bộ mô hình và layout; trả về (file GLB, file layout)."""
    target = out_dir or MODELS_DIR / PROFILE_MODELS_DIR / safe_file_stem(profile.name)
    files = generate_models(profile, target)
    layout = build_layout(profile, files)
    path = layout_path or DEFAULT_LAYOUT
    path.parent.mkdir(parents=True, exist_ok=True)
    layout.save(path)
    return files, path


def main(argv: list[str] | None = None) -> int:
    """CLI: sinh bộ mô hình từ hồ sơ trong thư mục dữ liệu hoặc từ file YAML."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Sinh model 3D + layout từ hồ sơ máy")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--profile", help="tên hồ sơ trong thư mục dữ liệu người dùng")
    source.add_argument("--profile-file", type=Path, help="file YAML của hồ sơ")
    parser.add_argument("--out", type=Path, default=None, help="thư mục ghi GLB")
    parser.add_argument("--layout", type=Path, default=None, help="file layout cần ghi")
    args = parser.parse_args(argv)
    if args.profile_file is not None:
        profile = parse_profile(args.profile_file.read_text(encoding="utf-8"), args.profile_file.name)
    else:
        profile = ProfileStore().load(args.profile)
    files, layout = generate(profile, args.out, args.layout)
    for name, path in files.items():
        print(f"  {name}: {path}")
    print(f"  layout: {layout}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
