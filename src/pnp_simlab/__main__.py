"""Command line entry point: gui | serve | run-scenario."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from pnp_simlab.emulators.camera_service import make_frame_provider
from pnp_simlab.emulators.feeder_bus import FeederBus, FeederBusServer
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.http_server import HttpServer
from pnp_simlab.servers.line_server import LineServer, SimContext


def main(argv: list[str] | None = None) -> int:
    """Parse the command line and run the requested command."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="pnp_simlab", description="MS PnP SimLab")
    sub = parser.add_subparsers(dest="command", required=True)
    serve = sub.add_parser("serve", help="run the SimLab servers headless")
    serve.add_argument("--layout", required=True, help="layout YAML file")
    serve.add_argument("--headless", action="store_true", help="run as fast as possible")
    serve.add_argument("--motion-port", type=int, default=5555)
    serve.add_argument("--feeder-port", type=int, default=5556)
    serve.add_argument("--http-port", type=int, default=8765)
    gui = sub.add_parser("gui", help="open the SimLab window")
    gui.add_argument("--layout", default=None, help="layout YAML file to open")
    run = sub.add_parser("run-scenario", help="run an automated scenario")
    run.add_argument("scenario", help="scenario YAML file")
    run.add_argument("--report", default=None, help="report output directory")
    args = parser.parse_args(argv)
    if args.command == "serve":
        return _serve(args)
    if args.command == "gui":
        from pnp_simlab.ui.main_window import run_gui

        return run_gui(args.layout)
    from pnp_simlab.scenario.runner import run_scenario_file

    return run_scenario_file(args.scenario, args.report)


def _serve(args: argparse.Namespace) -> int:
    layout = Layout.load(Path(args.layout))
    context = SimContext(layout)
    line = LineServer(context, port=args.motion_port, headless=args.headless)
    feeder = FeederBusServer(FeederBus(context.world), port=args.feeder_port)
    http = HttpServer(
        context, port=args.http_port, frame_provider=make_frame_provider(context)
    )
    line.start()
    feeder.start()
    http.start()
    print(f"SimLab serving layout {layout.name!r}")
    print(f"  motion  tcp://127.0.0.1:{line.port}")
    print(f"  feeder  tcp://127.0.0.1:{feeder.port}")
    print(f"  http    http://127.0.0.1:{http.port}")
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        http.stop()
        feeder.stop()
        line.stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
