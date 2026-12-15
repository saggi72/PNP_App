"""Draggable components of the SimLab workbench.

Every component carries an ``id``, a table position (``x_mm``, ``y_mm``) and an
optional rectangular footprint used for reach and overlap checks. Coordinates
are in work-area millimetres; the work area origin is the coordinate origin.
"""
from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field


class ModelSourceSpec(BaseModel):
    """A GLB/STL model file that replaces the procedural shape of a component.

    Files live in ``assets/models/`` unless an absolute path is given. The
    transforms place the model on the component's node: scale, then rotation,
    then translation, all around the model origin.
    """

    file: str
    scale: float = 1.0
    offset_mm: tuple[float, float, float] = (0.0, 0.0, 0.0)
    rotation_deg: tuple[float, float, float] = (0.0, 0.0, 0.0)
    material_override: str | None = None


class ComponentBase(BaseModel):
    """Common fields of every draggable component."""

    id: str
    x_mm: float = 0.0
    y_mm: float = 0.0
    footprint_x_mm: float = 0.0
    footprint_y_mm: float = 0.0
    model_source: Literal["procedural"] | ModelSourceSpec = "procedural"

    def bounds(self) -> tuple[float, float, float, float] | None:
        """Return (x0, y0, x1, y1) when the component occupies table space."""
        if self.footprint_x_mm <= 0.0 or self.footprint_y_mm <= 0.0:
            return None
        return (
            self.x_mm,
            self.y_mm,
            self.x_mm + self.footprint_x_mm,
            self.y_mm + self.footprint_y_mm,
        )


class WorkArea(ComponentBase):
    """The machine table; exactly one per layout."""

    kind: Literal["work_area"] = "work_area"
    size_x_mm: float = 500.0
    size_y_mm: float = 500.0
    origin_x_mm: float = 0.0
    origin_y_mm: float = 0.0


class Gantry(ComponentBase):
    """XY gantry with travel limits and mechanical imperfections."""

    kind: Literal["gantry"] = "gantry"
    travel_x_mm: float = 400.0
    travel_y_mm: float = 400.0
    max_speed_mm_s: float = 300.0
    max_accel_mm_s2: float = 2000.0
    backlash_mm: float = 0.02
    position_noise_sigma_mm: float = 0.005
    lost_step_probability: float = 0.0


class Head(ComponentBase):
    """The pick head with 1-4 nozzles."""

    kind: Literal["head"] = "head"
    nozzle_count: int = Field(default=2, ge=1, le=4)
    nozzle_offset_x_mm: list[float] = Field(default_factory=lambda: [0.0, 25.0])
    nozzle_offset_y_mm: list[float] = Field(default_factory=lambda: [0.0, 0.0])
    z_travel_mm: float = 30.0
    rotation_speed_deg_s: float = 180.0
    # ASSUMPTION: safe_z_mm lives on the head so a MachineConfig roundtrips unchanged.
    safe_z_mm: float = -2.0


class NozzleTip(ComponentBase):
    """A Juki style nozzle tip, mounted on the head or stored in the changer."""

    kind: Literal["nozzle_tip"] = "nozzle_tip"
    tip_type: Literal["501", "502", "503", "504", "505"] = "502"
    diameter_mm: float = 0.5
    runout_um: float = 20.0
    location: Literal["head", "changer"] = "head"
    nozzle_index: int = 0


class CameraBase(ComponentBase):
    """Shared camera optics and mounting fields."""

    width_px: int = 1280
    height_px: int = 960
    um_per_px: float = 10.0
    distortion_k1: float = 0.0
    noise_sigma: float = 2.0
    brightness: float = 1.0
    mount_offset_x_mm: float = 0.0
    mount_offset_y_mm: float = 0.0


class CameraTop(CameraBase):
    """Camera mounted on the head, looking down at the board."""

    kind: Literal["camera_top"] = "camera_top"


class CameraBottom(CameraBase):
    """Fixed camera on the table, looking up at the nozzle."""

    kind: Literal["camera_bottom"] = "camera_bottom"
    footprint_x_mm: float = 40.0
    footprint_y_mm: float = 40.0


class FeederRail(ComponentBase):
    """A rail that holds tape feeders."""

    kind: Literal["feeder_rail"] = "feeder_rail"
    slot_count: int = Field(default=20, ge=1)
    slot_pitch_mm: float = 15.0
    footprint_x_mm: float = 300.0
    footprint_y_mm: float = 40.0


class TapeFeeder(ComponentBase):
    """A tape feeder mounted on a rail slot."""

    kind: Literal["tape_feeder"] = "tape_feeder"
    slot: int = Field(default=0, ge=0)
    rail_id: str = ""
    width_mm: Literal[8, 12, 16, 24] = 8
    pitch_mm: Literal[1, 2, 4, 8] = 4
    part_code: str = "R0603"
    package: str = "0603"
    count: int = Field(default=1000, ge=0)
    pocket_offset_sigma_mm: float = 0.05
    jam_probability: float = 0.0
    footprint_x_mm: float = 20.0
    footprint_y_mm: float = 60.0


class StripFeeder(ComponentBase):
    """A strip feeder with rows x columns of parts."""

    kind: Literal["strip_feeder"] = "strip_feeder"
    rows: int = Field(default=1, ge=1)
    cols: int = Field(default=10, ge=1)
    pitch_mm: float = 4.0
    part_code: str = "C0603"
    package: str = "0603"
    count: int = Field(default=50, ge=0)
    footprint_x_mm: float = 20.0
    footprint_y_mm: float = 60.0


class ICTray(ComponentBase):
    """An IC tray with rows x columns of pockets."""

    kind: Literal["ic_tray"] = "ic_tray"
    rows: int = Field(default=5, ge=1)
    cols: int = Field(default=10, ge=1)
    pitch_x_mm: float = 12.0
    pitch_y_mm: float = 12.0
    part_code: str = "IC_SOIC8"
    package: str = "SOIC8"
    count: int = Field(default=50, ge=0)
    footprint_x_mm: float = 130.0
    footprint_y_mm: float = 70.0


class Fiducial(BaseModel):
    """A board fiducial mark in board coordinates."""

    x_mm: float
    y_mm: float


class Placement(BaseModel):
    """One placement target in board coordinates."""

    ref: str
    x_mm: float
    y_mm: float
    rotation_deg: float = 0.0
    part_code: str = ""


class PcbTable(ComponentBase):
    """The PCB table with one board, fiducials and placement targets."""

    kind: Literal["pcb_table"] = "pcb_table"
    board_width_mm: float = 200.0
    board_height_mm: float = 150.0
    fiducials: list[Fiducial] = Field(default_factory=list)
    placements: list[Placement] = Field(default_factory=list)
    footprint_x_mm: float = 250.0
    footprint_y_mm: float = 200.0


class NozzleChanger(ComponentBase):
    """A station that stores spare nozzle tips."""

    kind: Literal["nozzle_changer"] = "nozzle_changer"
    cell_count: int = Field(default=4, ge=1)
    footprint_x_mm: float = 60.0
    footprint_y_mm: float = 30.0


class RejectBin(ComponentBase):
    """A bin for parts that failed pick or alignment."""

    kind: Literal["reject_bin"] = "reject_bin"
    cell_count: int = Field(default=1, ge=1)
    footprint_x_mm: float = 40.0
    footprint_y_mm: float = 40.0


class VacuumPump(ComponentBase):
    """Vacuum pump and pressure sensor behaviour."""

    kind: Literal["vacuum_pump"] = "vacuum_pump"
    pressure_with_part_kpa: float = -55.0
    pressure_open_kpa: float = -30.0
    pressure_off_kpa: float = 0.0
    noise_kpa: float = 0.5
    leak_rate_kpa_s: float = 2.0


class Safety(ComponentBase):
    """E-STOP button and door switch."""

    kind: Literal["safety"] = "safety"
    estop_pressed: bool = False
    door_open: bool = False


Component = Annotated[
    WorkArea | Gantry | Head | NozzleTip | CameraTop | CameraBottom | FeederRail | TapeFeeder | StripFeeder | ICTray | PcbTable | NozzleChanger | RejectBin | VacuumPump | Safety,
    Field(discriminator="kind"),
]

FEEDER_KINDS = ("tape_feeder", "strip_feeder", "ic_tray")
