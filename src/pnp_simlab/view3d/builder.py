"""Build a :class:`SceneGraph` from a :class:`SimLayout`.

Layout coordinates are work-area millimetres with Z up; the work-area origin
is the coordinate origin. Every component becomes a node named by its id,
except the gantry and head components whose meshes live on the kinematic
chain nodes (``gantry_y``, ``beam_x``, ``head``, ...).

ASSUMPTION: board coordinates (fiducials, placements) have their origin at the
board's bottom-left corner; the board is centred on its PCB table node.
"""
from __future__ import annotations

import pyvista as pv

from pnp_simlab.model.components import (
    CameraBottom,
    CameraTop,
    ComponentBase,
    FeederRail,
    Gantry,
    Head,
    ICTray,
    ModelSourceSpec,
    NozzleChanger,
    NozzleTip,
    PcbTable,
    RejectBin,
    Safety,
    StripFeeder,
    TapeFeeder,
    VacuumPump,
    WorkArea,
)
from pnp_simlab.model.layout import Layout
from pnp_simlab.view3d.assets import ModelCache, ModelSource
from pnp_simlab.view3d.geometry.ballscrew import (
    BallscrewParams,
    ballscrew_shaft,
    threaded_shaft,
)
from pnp_simlab.view3d.geometry.camera import CameraParams, camera_module
from pnp_simlab.view3d.geometry.extrusion import ExtrusionParams, extrusion_bar
from pnp_simlab.view3d.geometry.feeder import (
    ReelParams,
    StripFeederParams,
    TapeFeederParams,
    feeder_label,
    reel,
    strip_feeder,
    tape_feeder,
)
from pnp_simlab.view3d.geometry.head import HeadPlateParams, ZAxisParams, head_plate, z_axis_block
from pnp_simlab.view3d.geometry.misc import (
    EStopParams,
    NozzleChangerParams,
    PumpParams,
    RejectBoxParams,
    estop_button,
    nozzle_changer,
    reject_box,
    vacuum_pump,
)
from pnp_simlab.view3d.geometry.motors import MotorParams, stepper_motor
from pnp_simlab.view3d.geometry.nozzle import NozzleParams, nozzle_tip
from pnp_simlab.view3d.geometry.pcb import PcbParams, pcb_board
from pnp_simlab.view3d.geometry.rails import (
    CarriageBlockParams,
    LinearRailParams,
    carriage_block,
    linear_rail,
)
from pnp_simlab.view3d.geometry.tray import TrayParams, ic_tray
from pnp_simlab.view3d.materials import MATERIALS
from pnp_simlab.view3d.scene import (
    Layer,
    SceneGraph,
    add_kinematic_chain,
    rotation_x,
    rotation_z,
    translation,
)

# Machine heights in mm — mặc định, sửa trong layout khi cần đúng máy thật.
TABLE_THICKNESS_MM = 10.0
FRAME_HEIGHT_MM = 600.0
FRAME_PROFILE_MM = 40.0
GANTRY_Z_MM = 60.0
BEAM_Z_MM = 90.0
HEAD_Z_MM = 120.0
FEEDER_HEIGHT_MM = 40.0
NOZZLE_HANG_MM = 10.0
PCB_THICKNESS_MM = 1.6
PCB_FEATURE_HEIGHT_MM = 0.01
PCB_FIDUCIAL_DIAMETER_MM = 1.0

# Model files (GLB/STL) are read once per (path, mtime) and shared by every build.
MODEL_CACHE = ModelCache()


def _add_model_source(
    graph: SceneGraph, component: ComponentBase, node_name: str, default_material: str
) -> bool:
    """Add the component's GLB/STL model when ``model_source`` is set.

    Returns True when the model replaced the procedural shape. Each GLB node
    keeps its own material name; unknown names fall back to ``default_material``
    and ``material_override`` wins over both.
    """
    source = component.model_source
    if not isinstance(source, ModelSourceSpec):
        return False
    parts = MODEL_CACHE.load_parts(
        ModelSource(
            file=source.file,
            scale=source.scale,
            offset_mm=source.offset_mm,
            rotation_deg=source.rotation_deg,
        )
    )
    for mesh, material in parts:
        name = source.material_override or material or default_material
        if name not in MATERIALS:
            name = default_material
        graph.add_mesh(node_name, mesh, name)
    return True


def build_scene(layout: Layout) -> SceneGraph:
    """Build the full 3D scene graph from a layout."""
    graph = SceneGraph()
    graph.add_node("base", layer=Layer.FRAME)
    _build_frame(graph, layout)
    _build_gantry(graph, layout)
    _build_components(graph, layout)
    return graph


def _build_frame(graph: SceneGraph, layout: Layout) -> None:
    area = layout.first("work_area")
    size_x = area.size_x_mm if isinstance(area, WorkArea) else 500.0
    size_y = area.size_y_mm if isinstance(area, WorkArea) else 500.0
    origin_x = area.origin_x_mm if isinstance(area, WorkArea) else 0.0
    origin_y = area.origin_y_mm if isinstance(area, WorkArea) else 0.0
    table = pv_box(size_x, size_y, TABLE_THICKNESS_MM)
    table.translate((0.0, 0.0, -TABLE_THICKNESS_MM), inplace=True)
    node = graph.add_node(
        area.id if area is not None else "work_area",
        parent="base",
        local_matrix=translation(origin_x, origin_y, 0.0),
        layer=Layer.FRAME,
    )
    # A machine-profile frame model (tools/pnp_models/profile_models.py) replaces
    # the procedural table, posts and beams.
    if area is not None and _add_model_source(graph, area, node.name, "aluminum_raw"):
        return
    graph.add_mesh(node.name, table, "aluminum_raw")

    post = extrusion_bar(ExtrusionParams(width_mm=FRAME_PROFILE_MM, length_mm=FRAME_HEIGHT_MM))
    post.rotate_y(-90.0, inplace=True)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            name = f"frame_post_{'l' if sx < 0 else 'r'}{'b' if sy < 0 else 'f'}"
            graph.add_node(
                name,
                parent="base",
                local_matrix=translation(origin_x + sx * size_x / 2.0, origin_y + sy * size_y / 2.0, 0.0),
                layer=Layer.FRAME,
            )
            graph.add_mesh(name, post.copy(), "aluminum_anodized")

    beam_x = extrusion_bar(ExtrusionParams(width_mm=FRAME_PROFILE_MM, length_mm=size_x))
    for sy in (-1.0, 1.0):
        name = f"frame_beam_x_{'b' if sy < 0 else 'f'}"
        graph.add_node(
            name,
            parent="base",
            local_matrix=translation(
                origin_x - size_x / 2.0, origin_y + sy * size_y / 2.0, FRAME_HEIGHT_MM - FRAME_PROFILE_MM
            ),
            layer=Layer.FRAME,
        )
        graph.add_mesh(name, beam_x.copy(), "aluminum_anodized")
    beam_y = extrusion_bar(ExtrusionParams(width_mm=FRAME_PROFILE_MM, length_mm=size_y))
    beam_y.rotate_z(90.0, inplace=True)
    for sx in (-1.0, 1.0):
        name = f"frame_beam_y_{'l' if sx < 0 else 'r'}"
        graph.add_node(
            name,
            parent="base",
            local_matrix=translation(
                origin_x + sx * size_x / 2.0, origin_y - size_y / 2.0, FRAME_HEIGHT_MM - FRAME_PROFILE_MM
            ),
            layer=Layer.FRAME,
        )
        graph.add_mesh(name, beam_y.copy(), "aluminum_anodized")


def _build_gantry(graph: SceneGraph, layout: Layout) -> None:
    gantry = layout.first("gantry")
    travel_x = gantry.travel_x_mm if isinstance(gantry, Gantry) else 400.0
    travel_y = gantry.travel_y_mm if isinstance(gantry, Gantry) else 400.0
    head = layout.first("head")
    nozzle_count = head.nozzle_count if isinstance(head, Head) else 2
    offsets_x = head.nozzle_offset_x_mm if isinstance(head, Head) else [0.0, 25.0]
    offsets_y = head.nozzle_offset_y_mm if isinstance(head, Head) else [0.0, 0.0]
    z_travel = head.z_travel_mm if isinstance(head, Head) else 30.0

    add_kinematic_chain(graph, nozzle_count)

    rail_y = linear_rail(LinearRailParams(length_mm=travel_y))
    rail_y.rotate_z(90.0, inplace=True)
    screw_y = ballscrew_shaft(BallscrewParams(length_mm=travel_y))
    screw_y.rotate_z(90.0, inplace=True)
    motor_y = stepper_motor(MotorParams(frame="NEMA17"))
    motor_y.rotate_z(90.0, inplace=True)
    graph.set_local_matrix("gantry_y", translation(0.0, 0.0, GANTRY_Z_MM))
    for sx in (-1.0, 1.0):
        rail = rail_y.copy()
        rail.translate((sx * travel_x / 2.0, 0.0, 0.0), inplace=True)
        graph.add_mesh("gantry_y", rail, "steel_ground")
    graph.add_mesh("gantry_y", screw_y, "steel_ground")
    graph.add_mesh("gantry_y", motor_y, "steel_black_oxide")
    graph.add_detail_mesh(
        "gantry_y", threaded_shaft(BallscrewParams(length_mm=travel_y)).rotate_z(90.0), "steel_ground"
    )

    beam = extrusion_bar(ExtrusionParams(width_mm=FRAME_PROFILE_MM, length_mm=travel_x + 100.0))
    beam.translate((-(travel_x + 100.0) / 2.0, 0.0, 0.0), inplace=True)
    rail_x = linear_rail(LinearRailParams(length_mm=travel_x))
    rail_x.translate((-travel_x / 2.0, 0.0, FRAME_PROFILE_MM), inplace=True)
    screw_x = ballscrew_shaft(BallscrewParams(length_mm=travel_x))
    screw_x.translate((-travel_x / 2.0, 0.0, FRAME_PROFILE_MM + 10.0), inplace=True)
    motor_x = stepper_motor(MotorParams(frame="NEMA17"))
    motor_x.translate((travel_x / 2.0 + 15.0, 0.0, FRAME_PROFILE_MM), inplace=True)
    graph.set_local_matrix("beam_x", translation(0.0, 0.0, BEAM_Z_MM - GANTRY_Z_MM))
    graph.add_mesh("beam_x", beam, "aluminum_anodized")
    graph.add_mesh("beam_x", rail_x, "steel_ground")
    graph.add_mesh("beam_x", screw_x, "steel_ground")
    graph.add_mesh("beam_x", motor_x, "steel_black_oxide")
    graph.add_detail_mesh(
        "beam_x",
        threaded_shaft(BallscrewParams(length_mm=travel_x)).translate(
            (-travel_x / 2.0, 0.0, FRAME_PROFILE_MM + 10.0)
        ),
        "steel_ground",
    )

    carriage = carriage_block(CarriageBlockParams())
    carriage.translate((-20.0, 0.0, FRAME_PROFILE_MM), inplace=True)
    graph.set_local_matrix("carriage_x", translation(0.0, 0.0, 0.0))
    graph.add_mesh("carriage_x", carriage, "aluminum_anodized")

    plate = head_plate(HeadPlateParams())
    plate.translate((0.0, 0.0, HEAD_Z_MM - BEAM_Z_MM), inplace=True)
    graph.set_local_matrix("head", translation(0.0, 0.0, HEAD_Z_MM - BEAM_Z_MM))
    graph.add_mesh("head", plate, "aluminum_anodized")

    for index in range(nozzle_count):
        letter = "abcd"[index]
        z_name = f"z{index + 1}"
        rotate_name = f"rotate_{letter}"
        tip_name = f"nozzle_tip_{index + 1}"
        component_name = f"component_{index + 1}"
        graph.set_local_matrix(
            z_name, translation(offsets_x[index], offsets_y[index], -HeadPlateParams().thickness_mm)
        )
        graph.add_mesh(z_name, z_axis_block(ZAxisParams(travel_mm=z_travel)), "aluminum_anodized")
        graph.set_local_matrix(rotate_name, translation(0.0, 0.0, -z_travel))
        graph.add_mesh(rotate_name, stepper_motor(MotorParams(frame="NEMA11", shaft="hollow")), "steel_black_oxide")
        graph.set_local_matrix(tip_name, translation(0.0, 0.0, -NOZZLE_HANG_MM))
        graph.set_local_matrix(component_name, translation(0.0, 0.0, -NozzleParams().length_mm))


def _build_components(graph: SceneGraph, layout: Layout) -> None:
    changer_node: str | None = None
    for component in layout.components:
        if isinstance(component, (WorkArea, Gantry, Head)):
            continue
        if isinstance(component, NozzleTip):
            if component.location == "head" and component.nozzle_index < 4:
                chain_name = f"nozzle_tip_{component.nozzle_index + 1}"
                if chain_name in graph:
                    graph.add_mesh(
                        chain_name,
                        nozzle_tip(NozzleParams(tip_type=component.tip_type, diameter_mm=component.diameter_mm)),
                        "steel_ground",
                    )
            continue
        if isinstance(component, CameraTop):
            graph.add_node(
                component.id,
                parent="head",
                local_matrix=translation(component.mount_offset_x_mm, component.mount_offset_y_mm, 0.0),
                layer=Layer.HEAD,
            )
            if _add_model_source(graph, component, component.id, "plastic_black"):
                continue
            graph.add_mesh(component.id, camera_module(CameraParams()), "plastic_black")
            continue
        if isinstance(component, CameraBottom):
            graph.add_node(
                component.id,
                parent="base",
                local_matrix=translation(component.x_mm, component.y_mm, 0.0) @ rotation_x(180.0),
                layer=Layer.PCB,
            )
            if _add_model_source(graph, component, component.id, "plastic_black"):
                continue
            graph.add_mesh(component.id, camera_module(CameraParams()), "plastic_black")
            continue
        if isinstance(component, FeederRail):
            graph.add_node(
                component.id,
                parent="base",
                local_matrix=translation(component.x_mm, component.y_mm, 0.0),
                layer=Layer.FEEDER,
            )
            if _add_model_source(graph, component, component.id, "aluminum_anodized"):
                continue
            graph.add_mesh(
                component.id,
                extrusion_bar(
                    ExtrusionParams(width_mm=FRAME_PROFILE_MM, length_mm=component.footprint_x_mm)
                ),
                "aluminum_anodized",
            )
            continue
        if isinstance(component, TapeFeeder):
            graph.add_node(
                component.id,
                parent="base",
                local_matrix=translation(component.x_mm, component.y_mm, 0.0) @ rotation_z(90.0),
                layer=Layer.FEEDER,
            )
            if _add_model_source(graph, component, component.id, "plastic_black"):
                continue
            graph.add_mesh(
                component.id,
                tape_feeder(
                    TapeFeederParams(
                        width_mm=float(component.width_mm),
                        length_mm=component.footprint_y_mm,
                        height_mm=FEEDER_HEIGHT_MM,
                        pitch_mm=float(component.pitch_mm),
                        pocket_count=min(component.count, 20),
                    )
                ),
                "plastic_black",
            )
            reel_mesh = reel(ReelParams(width_mm=float(component.width_mm)))
            reel_mesh.translate(
                (0.0, -component.footprint_y_mm / 2.0 - 90.0, FEEDER_HEIGHT_MM), inplace=True
            )
            graph.add_mesh(component.id, reel_mesh, "plastic_black")
            label = feeder_label(component.id)
            label.translate(
                (component.footprint_y_mm / 2.0, 0.0, FEEDER_HEIGHT_MM + 1.5), inplace=True
            )
            graph.add_detail_mesh(component.id, label, "plastic_print")
            continue
        if isinstance(component, StripFeeder):
            graph.add_node(
                component.id,
                parent="base",
                local_matrix=translation(component.x_mm, component.y_mm, 0.0) @ rotation_z(90.0),
                layer=Layer.FEEDER,
            )
            if _add_model_source(graph, component, component.id, "plastic_black"):
                continue
            graph.add_mesh(
                component.id,
                strip_feeder(
                    StripFeederParams(
                        width_mm=component.footprint_x_mm,
                        length_mm=component.footprint_y_mm,
                        height_mm=20.0,
                    )
                ),
                "plastic_black",
            )
            label = feeder_label(component.id)
            label.translate(
                (component.footprint_y_mm / 2.0, 0.0, 20.0 + 1.5), inplace=True
            )
            graph.add_detail_mesh(component.id, label, "plastic_print")
            continue
        if isinstance(component, ICTray):
            graph.add_node(
                component.id,
                parent="base",
                local_matrix=translation(component.x_mm, component.y_mm, 0.0),
                layer=Layer.FEEDER,
            )
            if _add_model_source(graph, component, component.id, "plastic_black"):
                continue
            graph.add_mesh(
                component.id,
                ic_tray(
                    TrayParams(
                        width_mm=component.footprint_x_mm,
                        depth_mm=component.footprint_y_mm,
                        rows=component.rows,
                        cols=component.cols,
                        pocket_size_mm=min(component.pitch_x_mm, component.pitch_y_mm) * 0.8,
                    )
                ),
                "plastic_black",
            )
            continue
        if isinstance(component, PcbTable):
            half_w = component.board_width_mm / 2.0
            half_h = component.board_height_mm / 2.0
            graph.add_node(
                component.id,
                parent="base",
                local_matrix=translation(component.x_mm, component.y_mm, 0.0),
                layer=Layer.PCB,
            )
            if _add_model_source(graph, component, component.id, "fr4_green_mask"):
                continue
            graph.add_mesh(
                component.id,
                pcb_board(
                    PcbParams(
                        width_mm=component.board_width_mm,
                        depth_mm=component.board_height_mm,
                    )
                ),
                "fr4_green_mask",
            )
            for fiducial in component.fiducials:
                disc = pv.Cylinder(
                    center=(
                        fiducial.x_mm - half_w,
                        fiducial.y_mm - half_h,
                        PCB_THICKNESS_MM + PCB_FEATURE_HEIGHT_MM / 2.0,
                    ),
                    direction=(0.0, 0.0, 1.0),
                    radius=PCB_FIDUCIAL_DIAMETER_MM / 2.0,
                    height=PCB_FEATURE_HEIGHT_MM,
                    resolution=16,
                    capping=True,
                )
                graph.add_mesh(component.id, disc, "copper_hasl")
            for placement in component.placements:
                pad = pv.Box(
                    bounds=(
                        placement.x_mm - half_w - 0.5,
                        placement.x_mm - half_w + 0.5,
                        placement.y_mm - half_h - 0.5,
                        placement.y_mm - half_h + 0.5,
                        PCB_THICKNESS_MM,
                        PCB_THICKNESS_MM + PCB_FEATURE_HEIGHT_MM,
                    )
                )
                graph.add_mesh(component.id, pad, "copper_hasl")
            continue
        if isinstance(component, NozzleChanger):
            graph.add_node(
                component.id,
                parent="base",
                local_matrix=translation(component.x_mm, component.y_mm, 0.0),
                layer=Layer.HEAD,
            )
            if _add_model_source(graph, component, component.id, "aluminum_anodized"):
                continue
            graph.add_mesh(
                component.id,
                nozzle_changer(
                    NozzleChangerParams(
                        width_mm=component.footprint_x_mm,
                        depth_mm=component.footprint_y_mm,
                        slots=component.cell_count,
                    )
                ),
                "aluminum_anodized",
            )
            changer_node = component.id
            continue
        if isinstance(component, RejectBin):
            graph.add_node(
                component.id,
                parent="base",
                local_matrix=translation(component.x_mm, component.y_mm, 0.0),
                layer=Layer.PCB,
            )
            if _add_model_source(graph, component, component.id, "plastic_black"):
                continue
            graph.add_mesh(
                component.id,
                reject_box(
                    RejectBoxParams(
                        width_mm=component.footprint_x_mm,
                        depth_mm=component.footprint_y_mm,
                    )
                ),
                "plastic_black",
            )
            continue
        if isinstance(component, VacuumPump):
            graph.add_node(
                component.id,
                parent="base",
                local_matrix=translation(component.x_mm, component.y_mm, 0.0),
                layer=Layer.FRAME,
            )
            if _add_model_source(graph, component, component.id, "steel_black_oxide"):
                continue
            graph.add_mesh(component.id, vacuum_pump(PumpParams()), "steel_black_oxide")
            continue
        if isinstance(component, Safety):
            graph.add_node(
                component.id,
                parent="base",
                local_matrix=translation(component.x_mm, component.y_mm, 0.0),
                layer=Layer.FRAME,
            )
            if _add_model_source(graph, component, component.id, "plastic_black"):
                continue
            graph.add_mesh(component.id, estop_button(EStopParams()), "plastic_black")
            continue

    for component in layout.by_kind("nozzle_tip"):
        if isinstance(component, NozzleTip) and component.location == "changer" and changer_node:
            graph.add_mesh(
                changer_node,
                nozzle_tip(NozzleParams(tip_type=component.tip_type)),
                "steel_ground",
            )


def pv_box(size_x: float, size_y: float, size_z: float) -> pv.PolyData:
    """Axis aligned box centred on X and Y with its top face at z = 0."""
    return pv.Box(
        bounds=(-size_x / 2.0, size_x / 2.0, -size_y / 2.0, size_y / 2.0, -size_z, 0.0)
    )
