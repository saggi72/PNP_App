"""App test fixtures: keep user preferences and data out of the real profile."""
from __future__ import annotations

import gc
from collections.abc import Iterator
from pathlib import Path

import pytest
from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication

from pnp_studio.ui.theme import LIGHT, apply_theme, current_font_scale, current_palette


@pytest.fixture(autouse=True)
def isolated_user_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Every app test writes preferences and logs into its own temp directory."""
    monkeypatch.setenv("PNP_STUDIO_HOME", str(tmp_path))
    yield
    # Back to the default light theme, scale 1. Re-styling restyles every live widget, which
    # is slow late in the run, so only do it when a test changed the theme.
    if current_palette() is not LIGHT or current_font_scale() != 1.0:
        apply_theme(QApplication.instance())


@pytest.fixture(autouse=True)
def delete_closed_widgets(qapp: QApplication) -> Iterator[None]:
    """Really delete widgets closed by the test, so later tests do not restyle them."""
    yield
    for widget in QApplication.topLevelWidgets():
        if not widget.isVisible():
            widget.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    gc.collect()
