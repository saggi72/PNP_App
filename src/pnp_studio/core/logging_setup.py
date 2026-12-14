"""Logging configuration with rotating file output."""
from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
_MAX_BYTES = 2 * 1024 * 1024
_BACKUP_COUNT = 5
_ROOT_MARKER = "pnp_studio_file_handler"


def setup_logging(log_dir: Path, level: str = "INFO") -> None:
    """Configure console and rotating file logging; safe to call repeatedly."""
    log_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(level.upper())
    formatter = logging.Formatter(_LOG_FORMAT)

    for handler in list(root.handlers):
        if getattr(handler, _ROOT_MARKER, False):
            root.removeHandler(handler)
            handler.close()

    file_handler = RotatingFileHandler(
        log_dir / "pnp_studio.log",
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    setattr(file_handler, _ROOT_MARKER, True)
    root.addHandler(file_handler)

    if not any(type(handler) is logging.StreamHandler for handler in root.handlers):
        console = logging.StreamHandler()
        console.setFormatter(formatter)
        root.addHandler(console)
