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


def atomic_write_text(path: Path, text: str) -> None:
    """Write ``text`` to ``path`` via a temporary file and an atomic rename."""
    import os
    import tempfile

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
