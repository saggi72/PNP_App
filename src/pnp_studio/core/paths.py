"""User data directory resolution."""
from __future__ import annotations

import os
import sys
from pathlib import Path

_ENV_OVERRIDE = "PNP_STUDIO_HOME"


def user_data_dir() -> Path:
    """Return the per-user data directory, creating it when missing.

    PNP_STUDIO_HOME overrides the location (used by tests and portable installs).
    """
    override = os.environ.get(_ENV_OVERRIDE)
    if override:
        path = Path(override)
    elif sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        path = base / "MSPnPStudio"
    else:
        path = Path.home() / ".mspnpstudio"
    path.mkdir(parents=True, exist_ok=True)
    return path
