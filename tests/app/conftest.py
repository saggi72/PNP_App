"""App test fixtures: keep user preferences and data out of the real profile."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from PyQt6.QtWidgets import QApplication

from pnp_studio.ui.theme import apply_theme


@pytest.fixture(autouse=True)
def isolated_user_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Every app test writes preferences and logs into its own temp directory."""
    monkeypatch.setenv("PNP_STUDIO_HOME", str(tmp_path))
    yield
    apply_theme(QApplication.instance())  # back to the default light theme, scale 1
