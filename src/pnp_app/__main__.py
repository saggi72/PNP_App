"""Command line entry point: python -m pnp_app [--layout PATH]."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pnp_simlab.model.layout import Layout

DEFAULT_LAYOUT = Path(__file__).resolve().parents[2] / "simlab_layouts" / "co_ban_2_nozzle.yaml"


def main(argv: list[str] | None = None) -> int:
    """Open the unified window with the given layout."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="pnp_app", description="MS PnP Studio — SimLab")
    parser.add_argument("--layout", default=str(DEFAULT_LAYOUT), help="layout YAML file")
    args = parser.parse_args(argv)
    layout_path = Path(args.layout)
    if not layout_path.is_file():
        print(f"Không thấy layout {layout_path}")
        return 1
    layout = Layout.load(layout_path)
    from PyQt6.QtWidgets import QApplication

    from pnp_app.ui.unified_window import UnifiedWindow
    from pnp_studio.ui.theme import apply_theme

    app: QApplication | None = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    apply_theme(app)
    window = UnifiedWindow(layout)
    window.show()
    return int(app.exec())


if __name__ == "__main__":
    raise SystemExit(main())
