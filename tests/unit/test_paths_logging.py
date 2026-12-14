"""Tests for user data paths and logging setup."""
from __future__ import annotations

import logging
from pathlib import Path

import pytest

from pnp_studio.core.logging_setup import setup_logging
from pnp_studio.core.paths import user_data_dir


def test_pnp_studio_home_overrides(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    target = tmp_path / "custom_home"
    monkeypatch.setenv("PNP_STUDIO_HOME", str(target))
    assert user_data_dir() == target
    assert target.is_dir()


def test_user_data_dir_creates_directory(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    target = tmp_path / "nested" / "home"
    monkeypatch.setenv("PNP_STUDIO_HOME", str(target))
    assert user_data_dir().is_dir()


def test_setup_logging_writes_file(tmp_path: Path) -> None:
    setup_logging(tmp_path)
    logging.getLogger("test_logger").info("hello from test")
    log_file = tmp_path / "pnp_studio.log"
    assert log_file.exists()
    assert "hello from test" in log_file.read_text(encoding="utf-8")
    _teardown()


def test_setup_logging_twice_does_not_duplicate_handlers(tmp_path: Path) -> None:
    setup_logging(tmp_path)
    first = len(logging.getLogger().handlers)
    setup_logging(tmp_path)
    assert len(logging.getLogger().handlers) == first
    _teardown()


def _teardown() -> None:
    root = logging.getLogger()
    for handler in list(root.handlers):
        root.removeHandler(handler)
        handler.close()
