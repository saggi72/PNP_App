"""Command line entry point: python -m pnp_studio [--version]."""
from __future__ import annotations

import argparse
import importlib.resources
import logging
import sys

from pnp_studio import __version__
from pnp_studio.config.schema import MachineConfig
from pnp_studio.config.store import load_config

logger = logging.getLogger(__name__)


def _load_default_config() -> MachineConfig:
    resource = importlib.resources.files("pnp_studio.config").joinpath("default_machine.yaml")
    with importlib.resources.as_file(resource) as path:
        return load_config(path)


def main(argv: list[str] | None = None) -> int:
    """Run the application, or print the version when --version is given."""
    parser = argparse.ArgumentParser(prog="pnp_studio", description="MS PnP Studio")
    parser.add_argument("--version", action="store_true", help="print the version and exit")
    args = parser.parse_args(argv)
    if args.version:
        print(__version__)
        return 0
    logging.basicConfig(level=logging.INFO)
    from PyQt6.QtWidgets import QApplication

    from pnp_studio.core.events import EventBus
    from pnp_studio.hal.sim_driver import SimMotionDriver
    from pnp_studio.services.machine_controller import MachineController
    from pnp_studio.ui.main_window import MainWindow
    from pnp_studio.ui.theme import apply_theme

    cfg = _load_default_config()
    app = QApplication(sys.argv)
    apply_theme(app)
    bus = EventBus()
    driver = SimMotionDriver(cfg)
    controller = MachineController(driver, cfg, bus)
    controller.start()
    window = MainWindow(controller, bus, cfg)
    window.show()
    try:
        return app.exec()
    finally:
        controller.stop()


if __name__ == "__main__":
    raise SystemExit(main())
