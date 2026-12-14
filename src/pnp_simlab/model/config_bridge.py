"""Bridge between SimLab layouts and the app's MachineConfig.

``layout_to_config`` produces the config the app uses to talk to SimLab over
``socket://127.0.0.1:5555``. ``config_to_layout`` rebuilds a layout from a
config; the pair is stable: ``layout_to_config(config_to_layout(cfg)) == cfg``
for every config produced by ``layout_to_config``.
"""
from __future__ import annotations

import re

from pnp_simlab.model.components import (
    Component,
    FeederRail,
    Fiducial,
    Gantry,
    Head,
    PcbTable,
    Safety,
    TapeFeeder,
    VacuumPump,
    WorkArea,
)
from pnp_simlab.model.layout import Layout
from pnp_studio.config.schema import (
    AxisConfig,
    GcodeConfig,
    MachineConfig,
    MotionConfig,
    NozzleConfig,
    SimConfig,
)
from pnp_studio.core.errors import ErrorCode, PnpError

MOTION_PORT = "socket://127.0.0.1:5555"
Z_LETTERS = ("Z", "U", "V", "W")
ROTATION_LETTERS = ("A", "B", "C", "D")
Z_FEEDRATE_MM_S = 50.0
Z_ACCEL_MM_S2 = 500.0
ROTATION_ACCEL_DEG_S2 = 1000.0
NUMBER_PATTERN = r"-?\d+(?:\.\d+)?"


def layout_to_config(layout: Layout) -> MachineConfig:
    """Build a valid MachineConfig from a layout."""
    area = layout.first("work_area")
    gantry = layout.first("gantry")
    head = layout.first("head")
    pump = layout.first("vacuum_pump")
    if not isinstance(area, WorkArea):
        raise PnpError(ErrorCode.CONFIG_INVALID, "layout has no work_area")
    if not isinstance(gantry, Gantry):
        raise PnpError(ErrorCode.CONFIG_INVALID, "layout has no gantry")
    if not isinstance(head, Head):
        raise PnpError(ErrorCode.CONFIG_INVALID, "layout has no head")
    if not isinstance(pump, VacuumPump):
        raise PnpError(ErrorCode.CONFIG_INVALID, "layout has no vacuum_pump")
    axes = _axes(gantry, head)
    nozzles = _nozzles(head)
    actuators = _actuators(head)
    sensors = [f"n{index + 1}_pressure" for index in range(head.nozzle_count)]
    return MachineConfig(
        name=layout.name,
        axes=axes,
        nozzles=nozzles,
        actuators=actuators,
        sensors=sensors,
        safe_z_mm=head.safe_z_mm,
        motion=MotionConfig(driver="gcode", port=MOTION_PORT),
        gcode=_gcode(axes, actuators, sensors),
        sim=SimConfig(
            speedup=1.0,
            vacuum_on_kpa=pump.pressure_with_part_kpa,
            vacuum_off_kpa=pump.pressure_off_kpa,
        ),
    )


def config_to_layout(cfg: MachineConfig) -> Layout:
    """Build a layout that reproduces the given config through layout_to_config."""
    x_axis = cfg.axis("X")
    y_axis = cfg.axis("Y")
    nozzle_count = len(cfg.nozzles)
    z_axes = [cfg.axis(nozzle.z_axis) for nozzle in cfg.nozzles]
    z_travel = abs(min(axis.soft_min_mm for axis in z_axes)) if z_axes else 30.0
    rotation = cfg.axis(cfg.nozzles[0].rotation_axis) if cfg.nozzles else None
    rail_y = max(y_axis.soft_max_mm - 60.0, 0.0)
    components: list[Component] = [
        WorkArea(id="area", size_x_mm=x_axis.soft_max_mm, size_y_mm=y_axis.soft_max_mm),
        Gantry(
            id="gantry",
            travel_x_mm=x_axis.soft_max_mm,
            travel_y_mm=y_axis.soft_max_mm,
            max_speed_mm_s=x_axis.max_feedrate_mm_s,
            max_accel_mm_s2=x_axis.max_accel_mm_s2,
        ),
        Head(
            id="head",
            nozzle_count=nozzle_count,
            nozzle_offset_x_mm=[0.0] * nozzle_count,
            nozzle_offset_y_mm=[0.0] * nozzle_count,
            z_travel_mm=z_travel,
            rotation_speed_deg_s=rotation.max_feedrate_mm_s if rotation else 180.0,
            safe_z_mm=cfg.safe_z_mm,
        ),
        FeederRail(id="rail", x_mm=30.0, y_mm=rail_y, slot_count=20),
        TapeFeeder(id="f1", x_mm=40.0, y_mm=rail_y, slot=0, rail_id="rail"),
        PcbTable(
            id="table",
            x_mm=100.0,
            y_mm=100.0,
            fiducials=[Fiducial(x_mm=10.0, y_mm=10.0), Fiducial(x_mm=190.0, y_mm=140.0)],
        ),
        VacuumPump(
            id="pump",
            pressure_with_part_kpa=cfg.sim.vacuum_on_kpa,
            pressure_off_kpa=cfg.sim.vacuum_off_kpa,
        ),
        Safety(id="safety"),
    ]
    return Layout(name=cfg.name, components=components)


def position_reply(cfg: MachineConfig, position: dict[str, float]) -> str:
    """Build the M114 reply line from the axis letters."""
    return " ".join(
        f"{axis.gcode_letter}:{position.get(axis.name, 0.0):.3f}" for axis in cfg.axes
    )


def sensor_reply(index: int, value: float) -> str:
    """Build a sensor reply line for the sensor at the given index."""
    return f"P{index + 1}:{value:.1f}"


def check_reply_templates(cfg: MachineConfig) -> list[str]:
    """Verify that sample replies parse with the config's own regexes.

    Returns a list of problems; an empty list means every template matches.
    """
    problems: list[str] = []
    position = {axis.name: 1.5 for axis in cfg.axes}
    line = position_reply(cfg, position)
    match = re.search(cfg.gcode.position_regex, line)
    if match is None:
        problems.append(
            f"position_regex {cfg.gcode.position_regex!r} does not match sample reply {line!r}"
        )
    else:
        for axis in cfg.axes:
            if axis.gcode_letter not in match.groupdict():
                problems.append(
                    f"position_regex has no named group {axis.gcode_letter!r} "
                    f"for axis {axis.name}"
                )
    for index, sensor in enumerate(cfg.sensors):
        pattern = cfg.gcode.sensor_regex.get(sensor)
        if pattern is None:
            problems.append(f"gcode.sensor_regex has no entry for sensor {sensor!r}")
            continue
        line = sensor_reply(index, -55.0)
        match = re.search(pattern, line)
        if match is None:
            problems.append(f"sensor_regex for {sensor!r} does not match sample reply {line!r}")
        elif "value" not in match.groupdict():
            problems.append(f"sensor_regex for {sensor!r} has no named group 'value'")
    return problems


def _axes(gantry: Gantry, head: Head) -> list[AxisConfig]:
    axes = [
        AxisConfig(
            name="X",
            gcode_letter="X",
            soft_min_mm=0.0,
            soft_max_mm=gantry.travel_x_mm,
            max_feedrate_mm_s=gantry.max_speed_mm_s,
            max_accel_mm_s2=gantry.max_accel_mm_s2,
        ),
        AxisConfig(
            name="Y",
            gcode_letter="Y",
            soft_min_mm=0.0,
            soft_max_mm=gantry.travel_y_mm,
            max_feedrate_mm_s=gantry.max_speed_mm_s,
            max_accel_mm_s2=gantry.max_accel_mm_s2,
        ),
    ]
    for index in range(head.nozzle_count):
        axes.append(
            AxisConfig(
                name=f"Z{index + 1}",
                gcode_letter=Z_LETTERS[index],
                soft_min_mm=-head.z_travel_mm,
                soft_max_mm=0.0,
                max_feedrate_mm_s=Z_FEEDRATE_MM_S,
                max_accel_mm_s2=Z_ACCEL_MM_S2,
            )
        )
    for index in range(head.nozzle_count):
        axes.append(
            AxisConfig(
                name=ROTATION_LETTERS[index],
                gcode_letter=ROTATION_LETTERS[index],
                soft_min_mm=-360.0,
                soft_max_mm=360.0,
                max_feedrate_mm_s=head.rotation_speed_deg_s,
                max_accel_mm_s2=ROTATION_ACCEL_DEG_S2,
            )
        )
    return axes


def _nozzles(head: Head) -> list[NozzleConfig]:
    return [
        NozzleConfig(
            id=f"n{index + 1}",
            z_axis=f"Z{index + 1}",
            rotation_axis=ROTATION_LETTERS[index],
            vacuum_actuator=f"n{index + 1}_vac",
            blow_actuator=f"n{index + 1}_blow",
            pressure_sensor=f"n{index + 1}_pressure",
        )
        for index in range(head.nozzle_count)
    ]


def _actuators(head: Head) -> list[str]:
    names = ["pump"]
    for index in range(head.nozzle_count):
        names.extend([f"n{index + 1}_vac", f"n{index + 1}_blow"])
    names.extend(["light_top", "light_bottom"])
    return names


def _gcode(axes: list[AxisConfig], actuators: list[str], sensors: list[str]) -> GcodeConfig:
    actuator_on = {name: f"M42 P{10 + index} S255" for index, name in enumerate(actuators)}
    actuator_off = {name: f"M42 P{10 + index} S0" for index, name in enumerate(actuators)}
    sensor_cmd = {name: "M105" for name in sensors}
    sensor_regex = {
        name: f"P{index + 1}:(?P<value>{NUMBER_PATTERN})" for index, name in enumerate(sensors)
    }
    return GcodeConfig(
        ok_regex="^ok",
        error_regex="^(error|!!)",
        position_regex=_position_regex(axes),
        actuator_on=actuator_on,
        actuator_off=actuator_off,
        sensor_cmd=sensor_cmd,
        sensor_regex=sensor_regex,
    )


def _position_regex(axes: list[AxisConfig]) -> str:
    return " ".join(
        f"{axis.gcode_letter}:(?P<{axis.gcode_letter}>{NUMBER_PATTERN})" for axis in axes
    )
