"""Pydantic models describing the machine configuration."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


class AxisConfig(BaseModel):
    """One motion axis of the gantry."""

    name: str
    gcode_letter: str
    soft_min_mm: float
    soft_max_mm: float
    max_feedrate_mm_s: float
    max_accel_mm_s2: float
    home_mm: float = 0.0

    @model_validator(mode="after")
    def _limits_ordered(self) -> AxisConfig:
        if self.soft_min_mm >= self.soft_max_mm:
            raise ValueError(
                f"axis {self.name}: soft_min_mm ({self.soft_min_mm}) "
                f"must be < soft_max_mm ({self.soft_max_mm})"
            )
        return self


class NozzleConfig(BaseModel):
    """One pick-and-place nozzle and the hardware it uses."""

    id: str
    z_axis: str
    rotation_axis: str
    vacuum_actuator: str
    blow_actuator: str
    pressure_sensor: str


class MotionConfig(BaseModel):
    """Motion driver settings."""

    driver: Literal["sim", "gcode"] = "sim"
    port: str = ""
    baud: int = 115200
    command_timeout_s: float = 5.0
    home_timeout_s: float = 60.0
    watchdog_s: float = 10.0
    auto_reconnect: bool = True
    reconnect_interval_s: float = 5.0


class GcodeConfig(BaseModel):
    """G-code dialect: commands and response patterns, all configurable."""

    ok_regex: str
    error_regex: str
    firmware_cmd: str = "M115"
    home_cmd: str = "G28"
    move_cmd: str = "G0"
    wait_cmd: str = "M400"
    position_cmd: str = "M114"
    position_regex: str
    estop_cmd: str = "M112"
    actuator_on: dict[str, str]
    actuator_off: dict[str, str]
    sensor_cmd: dict[str, str]
    sensor_regex: dict[str, str]


class SimConfig(BaseModel):
    """Simulator behaviour."""

    speedup: float = 1.0
    vacuum_on_kpa: float = -60.0
    vacuum_off_kpa: float = 0.0
    vacuum_ramp_s: float = 0.3


class MachineConfig(BaseModel):
    """Complete machine configuration."""

    schema_version: int = 1
    name: str
    axes: list[AxisConfig]
    nozzles: list[NozzleConfig]
    actuators: list[str]
    sensors: list[str]
    safe_z_mm: float
    motion: MotionConfig = Field(default_factory=MotionConfig)
    gcode: GcodeConfig
    sim: SimConfig = Field(default_factory=SimConfig)

    @model_validator(mode="after")
    def _check_references(self) -> MachineConfig:
        axis_names = {axis.name for axis in self.axes}
        letters = {axis.gcode_letter for axis in self.axes}
        if len(axis_names) != len(self.axes):
            raise ValueError("axis names must be unique")
        if len(letters) != len(self.axes):
            raise ValueError("axis gcode letters must be unique")
        actuator_set = set(self.actuators)
        sensor_set = set(self.sensors)
        for nozzle in self.nozzles:
            references = (
                (nozzle.z_axis, axis_names, "axis"),
                (nozzle.rotation_axis, axis_names, "axis"),
                (nozzle.vacuum_actuator, actuator_set, "actuator"),
                (nozzle.blow_actuator, actuator_set, "actuator"),
                (nozzle.pressure_sensor, sensor_set, "sensor"),
            )
            for reference, pool, label in references:
                if reference not in pool:
                    raise ValueError(f"nozzle {nozzle.id}: unknown {label} {reference!r}")
        for actuator in self.actuators:
            if actuator not in self.gcode.actuator_on:
                raise ValueError(f"actuator {actuator!r} has no gcode.actuator_on template")
            if actuator not in self.gcode.actuator_off:
                raise ValueError(f"actuator {actuator!r} has no gcode.actuator_off template")
        return self

    def axis(self, name: str) -> AxisConfig:
        """Return the axis with the given name."""
        for axis in self.axes:
            if axis.name == name:
                return axis
        raise KeyError(name)
