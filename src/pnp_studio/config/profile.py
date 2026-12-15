"""Machine profile: one real (or simulated) pick-and-place machine, as the operator sees it.

A profile is the user-facing description — driver, serial port, firmware flavor,
axes and travel, nozzles with offsets, outputs and sensors as G-code templates,
cameras, feeders and speeds. :meth:`MachineProfile.to_machine_config` turns it
into the :class:`MachineConfig` the controller and drivers use.
"""
from __future__ import annotations

import re
from typing import Annotated, Literal

from pydantic import BaseModel, Field, model_validator

from pnp_studio.config.schema import (
    AxisConfig,
    GcodeConfig,
    MachineConfig,
    MotionConfig,
    NozzleConfig,
    SimConfig,
)
from pnp_studio.hal.dialects import NUMBER, Flavor, dialect

PROFILE_SCHEMA_VERSION = 1
SIMLAB_PROFILE_NAME = "SimLab"


class SerialSettings(BaseModel):
    """How to reach the controller board."""

    port: str = ""
    baud: int = 115200
    flavor: Flavor = "marlin"
    line_numbers: bool = False
    command_timeout_s: Annotated[float, Field(gt=0)] = 5.0
    home_timeout_s: Annotated[float, Field(gt=0)] = 60.0
    auto_reconnect: bool = True


class ProfileAxis(BaseModel):
    """One axis: G-code letter, travel and limits."""

    name: str
    letter: str = Field(min_length=1, max_length=1)
    min_mm: float = 0.0
    max_mm: float
    max_feed_mm_s: Annotated[float, Field(gt=0)] = 200.0
    max_accel_mm_s2: Annotated[float, Field(gt=0)] = 2000.0
    home_mm: float = 0.0

    @model_validator(mode="after")
    def _ordered(self) -> ProfileAxis:
        if self.min_mm >= self.max_mm:
            raise ValueError(f"axis {self.name}: min_mm must be < max_mm")
        return self


class ProfileNozzle(BaseModel):
    """One nozzle, its axes, offset from the head camera and its I/O names."""

    id: str
    z_axis: str
    rotation_axis: str
    offset_x_mm: float = 0.0
    offset_y_mm: float = 0.0
    vacuum_output: str
    blow_output: str
    pressure_sensor: str


class NozzleTip(BaseModel):
    """An exchangeable nozzle tip and the packages it can pick (glob patterns, empty = any)."""

    id: str = Field(min_length=1)
    tip_type: str = ""
    diameter_mm: Annotated[float, Field(gt=0)] = 0.5
    packages: list[str] = Field(default_factory=list)


class OutputSpec(BaseModel):
    """G-code lines switching an output (valve, pump, light) on and off."""

    on: str
    off: str


class SensorSpec(BaseModel):
    """G-code query and the regex (with a ``value`` group) that reads the reply."""

    command: str
    regex: str

    @model_validator(mode="after")
    def _has_value_group(self) -> SensorSpec:
        try:
            pattern = re.compile(self.regex)
        except re.error as exc:
            raise ValueError(f"sensor regex {self.regex!r}: {exc}") from exc
        if "value" not in pattern.groupindex:
            raise ValueError(f"sensor regex {self.regex!r} needs a (?P<value>...) group")
        return self


class CameraSpec(BaseModel):
    """Cameras fitted to the machine."""

    top: bool = True
    bottom: bool = True
    bottom_x_mm: float = 0.0
    bottom_y_mm: float = 0.0
    # USB cameras opened through OpenCV (-1 = none) and the top camera scale.
    top_usb_index: int = -1
    bottom_usb_index: int = -1
    top_um_per_px: Annotated[float, Field(gt=0)] = 20.0


class FrameSpec(BaseModel):
    """Overall size of the machine, used for the 3D model set."""

    size_x_mm: Annotated[float, Field(gt=0)] = 600.0
    size_y_mm: Annotated[float, Field(gt=0)] = 600.0
    feeder_count: Annotated[int, Field(ge=0)] = 10


class MachineProfile(BaseModel):
    """Everything needed to drive and draw one machine."""

    schema_version: int = PROFILE_SCHEMA_VERSION
    name: str = Field(min_length=1)
    driver: Literal["sim", "gcode"] = "gcode"
    serial: SerialSettings = Field(default_factory=SerialSettings)
    axes: list[ProfileAxis]
    safe_z_mm: float = 0.0
    nozzles: list[ProfileNozzle]
    outputs: dict[str, OutputSpec]
    sensors: dict[str, SensorSpec]
    camera: CameraSpec = Field(default_factory=CameraSpec)
    frame: FrameSpec = Field(default_factory=FrameSpec)
    speed_factor: Annotated[float, Field(gt=0, le=1.0)] = 1.0
    blow_pulse_ms: Annotated[int, Field(ge=10, le=5000)] = 100
    tips: list[NozzleTip] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_references(self) -> MachineProfile:
        names = [axis.name for axis in self.axes]
        letters = [axis.letter for axis in self.axes]
        if len(set(names)) != len(names):
            raise ValueError("axis names must be unique")
        if len(set(letters)) != len(letters):
            raise ValueError("axis letters must be unique")
        if not self.nozzles:
            raise ValueError("at least one nozzle is required")
        for nozzle in self.nozzles:
            for axis in (nozzle.z_axis, nozzle.rotation_axis):
                if axis not in names:
                    raise ValueError(f"nozzle {nozzle.id}: unknown axis {axis!r}")
            for output in (nozzle.vacuum_output, nozzle.blow_output):
                if output not in self.outputs:
                    raise ValueError(f"nozzle {nozzle.id}: unknown output {output!r}")
            if nozzle.pressure_sensor not in self.sensors:
                raise ValueError(f"nozzle {nozzle.id}: unknown sensor {nozzle.pressure_sensor!r}")
        return self

    def axis_names(self) -> list[str]:
        """Axis names in profile order."""
        return [axis.name for axis in self.axes]

    def to_machine_config(self) -> MachineConfig:
        """The controller configuration for this profile."""
        flavor = dialect(self.serial.flavor)
        letters = [axis.letter for axis in self.axes]
        return MachineConfig(
            name=self.name,
            axes=[
                AxisConfig(
                    name=axis.name,
                    gcode_letter=axis.letter,
                    soft_min_mm=axis.min_mm,
                    soft_max_mm=axis.max_mm,
                    max_feedrate_mm_s=axis.max_feed_mm_s * self.speed_factor,
                    max_accel_mm_s2=axis.max_accel_mm_s2,
                    home_mm=axis.home_mm,
                )
                for axis in self.axes
            ],
            nozzles=[
                NozzleConfig(
                    id=nozzle.id,
                    z_axis=nozzle.z_axis,
                    rotation_axis=nozzle.rotation_axis,
                    vacuum_actuator=nozzle.vacuum_output,
                    blow_actuator=nozzle.blow_output,
                    pressure_sensor=nozzle.pressure_sensor,
                )
                for nozzle in self.nozzles
            ],
            actuators=list(self.outputs),
            sensors=list(self.sensors),
            safe_z_mm=self.safe_z_mm,
            motion=MotionConfig(
                driver=self.driver,
                port=self.serial.port,
                baud=self.serial.baud,
                command_timeout_s=self.serial.command_timeout_s,
                home_timeout_s=self.serial.home_timeout_s,
                auto_reconnect=self.serial.auto_reconnect,
            ),
            gcode=GcodeConfig(
                ok_regex=flavor.ok_regex,
                error_regex=flavor.error_regex,
                firmware_cmd=flavor.firmware_cmd,
                home_cmd=flavor.home_cmd,
                move_cmd=flavor.move_cmd,
                wait_cmd=flavor.wait_cmd,
                position_cmd=flavor.position_cmd,
                position_regex=flavor.position_regex(letters),
                estop_cmd=flavor.estop_cmd,
                actuator_on={name: spec.on for name, spec in self.outputs.items()},
                actuator_off={name: spec.off for name, spec in self.outputs.items()},
                sensor_cmd={name: spec.command for name, spec in self.sensors.items()},
                sensor_regex={name: spec.regex for name, spec in self.sensors.items()},
            ),
            sim=SimConfig(),
        )


def profile_from_config(
    cfg: MachineConfig, name: str = SIMLAB_PROFILE_NAME, driver: Literal["sim", "gcode"] = "sim"
) -> MachineProfile:
    """A profile describing an existing configuration (e.g. the SimLab layout)."""
    return MachineProfile(
        name=name,
        driver=driver,
        serial=SerialSettings(
            port=cfg.motion.port,
            baud=cfg.motion.baud,
            command_timeout_s=cfg.motion.command_timeout_s,
            home_timeout_s=cfg.motion.home_timeout_s,
            auto_reconnect=cfg.motion.auto_reconnect,
        ),
        axes=[
            ProfileAxis(
                name=axis.name,
                letter=axis.gcode_letter,
                min_mm=axis.soft_min_mm,
                max_mm=axis.soft_max_mm,
                max_feed_mm_s=axis.max_feedrate_mm_s,
                max_accel_mm_s2=axis.max_accel_mm_s2,
                home_mm=axis.home_mm,
            )
            for axis in cfg.axes
        ],
        safe_z_mm=cfg.safe_z_mm,
        nozzles=[
            ProfileNozzle(
                id=nozzle.id,
                z_axis=nozzle.z_axis,
                rotation_axis=nozzle.rotation_axis,
                vacuum_output=nozzle.vacuum_actuator,
                blow_output=nozzle.blow_actuator,
                pressure_sensor=nozzle.pressure_sensor,
            )
            for nozzle in cfg.nozzles
        ],
        outputs={
            name: OutputSpec(on=cfg.gcode.actuator_on[name], off=cfg.gcode.actuator_off[name])
            for name in cfg.actuators
        },
        sensors={
            name: SensorSpec(
                command=cfg.gcode.sensor_cmd.get(name, "M105"),
                regex=cfg.gcode.sensor_regex.get(name, rf"(?P<value>{NUMBER})"),
            )
            for name in cfg.sensors
        },
        tips=default_tips(),
    )


def default_tips() -> list[NozzleTip]:
    """A common Juki-style tip set; edit the patterns to match the real library."""
    return [
        NozzleTip(id="N08", tip_type="Juki 502", diameter_mm=0.8, packages=["0201", "0402", "0603"]),
        NozzleTip(id="N14", tip_type="Juki 503", diameter_mm=1.4,
                  packages=["0603", "0805", "1206", "SOT*", "SOD*"]),
        NozzleTip(id="N24", tip_type="Juki 504", diameter_mm=2.4,
                  packages=["SOIC*", "SOP*", "QFN*", "QFP*", "TQFP*", "LQFP*", "IC_*"]),
    ]


def example_gcode_profile(name: str = "Máy PnP thật", flavor: Flavor = "marlin") -> MachineProfile:
    """A ready-to-edit two-nozzle G-code profile (Marlin pins as an example)."""
    return MachineProfile(
        name=name,
        driver="gcode",
        serial=SerialSettings(port="COM3", baud=115200, flavor=flavor),
        axes=[
            ProfileAxis(name="X", letter="X", max_mm=400.0, max_feed_mm_s=300.0),
            ProfileAxis(name="Y", letter="Y", max_mm=400.0, max_feed_mm_s=300.0),
            ProfileAxis(name="Z1", letter="Z", min_mm=-30.0, max_mm=0.0, max_feed_mm_s=50.0),
            ProfileAxis(name="R1", letter="A", min_mm=-360.0, max_mm=360.0, max_feed_mm_s=500.0),
            ProfileAxis(name="Z2", letter="B", min_mm=-30.0, max_mm=0.0, max_feed_mm_s=50.0),
            ProfileAxis(name="R2", letter="C", min_mm=-360.0, max_mm=360.0, max_feed_mm_s=500.0),
        ],
        safe_z_mm=0.0,
        nozzles=[
            ProfileNozzle(
                id="N1",
                z_axis="Z1",
                rotation_axis="R1",
                vacuum_output="n1_vac",
                blow_output="n1_blow",
                pressure_sensor="n1_pressure",
            ),
            ProfileNozzle(
                id="N2",
                z_axis="Z2",
                rotation_axis="R2",
                offset_x_mm=30.0,
                vacuum_output="n2_vac",
                blow_output="n2_blow",
                pressure_sensor="n2_pressure",
            ),
        ],
        outputs={
            "pump": OutputSpec(on="M42 P8 S255", off="M42 P8 S0"),
            "n1_vac": OutputSpec(on="M42 P9 S255", off="M42 P9 S0"),
            "n1_blow": OutputSpec(on="M42 P10 S255", off="M42 P10 S0"),
            "n2_vac": OutputSpec(on="M42 P11 S255", off="M42 P11 S0"),
            "n2_blow": OutputSpec(on="M42 P12 S255", off="M42 P12 S0"),
        },
        sensors={
            "n1_pressure": SensorSpec(command="M105 T0", regex=rf"T0:(?P<value>{NUMBER})"),
            "n2_pressure": SensorSpec(command="M105 T1", regex=rf"T1:(?P<value>{NUMBER})"),
        },
        camera=CameraSpec(top=True, bottom=True, bottom_x_mm=200.0, bottom_y_mm=20.0),
        frame=FrameSpec(size_x_mm=600.0, size_y_mm=600.0, feeder_count=16),
        tips=default_tips(),
    )
