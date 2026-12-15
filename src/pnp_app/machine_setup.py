"""Build the motion driver and configuration for a machine profile."""
from __future__ import annotations

from pnp_app.hal.simlab_driver import SimLabMotionDriver
from pnp_simlab.model.config_bridge import layout_to_config
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.config.profile import SIMLAB_PROFILE_NAME, MachineProfile, profile_from_config
from pnp_studio.config.profile_store import ProfileStore, dump_profile
from pnp_studio.config.schema import MachineConfig
from pnp_studio.hal.base import MotionDriver
from pnp_studio.hal.gcode_driver import GcodeMotionDriver
from pnp_studio.transport.serial_transport import SerialTransport


def simlab_profile(context: SimContext) -> MachineProfile:
    """The SimLab profile, generated from the current layout."""
    return profile_from_config(layout_to_config(context.layout), SIMLAB_PROFILE_NAME, "sim")


def ensure_simlab_profile(store: ProfileStore, context: SimContext) -> MachineProfile:
    """Write the SimLab profile when it is missing or out of date with the layout."""
    profile = simlab_profile(context)
    path = store.path_for(profile.name)
    current = path.read_text(encoding="utf-8") if path.is_file() else ""
    if current != dump_profile(profile):
        store.save(profile)
    return profile


def build_machine(
    profile: MachineProfile, context: SimContext
) -> tuple[MotionDriver, MachineConfig]:
    """Driver and configuration for a profile (SimLab world or G-code over serial)."""
    if profile.driver == "sim":
        return SimLabMotionDriver(context), layout_to_config(context.layout)
    cfg = profile.to_machine_config()
    transport = SerialTransport(profile.serial.port, profile.serial.baud)
    driver = GcodeMotionDriver(
        transport, cfg, profile.serial.flavor, profile.serial.line_numbers
    )
    return driver, cfg
