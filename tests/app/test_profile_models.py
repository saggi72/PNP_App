"""Tests of the 3D model set and SimLab layout generated from a machine profile."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.ui.profile_page import REPO_ROOT, ProfilePage
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_simlab.view3d.builder import build_scene
from pnp_studio.config.profile import example_gcode_profile
from pnp_studio.config.profile_store import ProfileStore

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.pnp_models import profile_models


def test_sizes_follow_the_profile() -> None:
    profile = example_gcode_profile()
    profile.axes[0].max_mm = 700.0
    size = profile_models.machine_size(profile)
    assert size.travel_x == 700.0
    assert size.frame_x >= 700.0 + 2 * profile_models.POST_MM
    assert len(size.nozzle_offsets) == 2


def test_generate_files_and_layout(tmp_path: Path) -> None:
    profile = example_gcode_profile("Máy thử")
    profile.frame.feeder_count = 12
    files, layout_path = profile_models.generate(profile, tmp_path / "m", tmp_path / "l.yaml")
    for path in files.values():
        assert path.is_file() and path.stat().st_size > 0
    layout = Layout.load(layout_path)
    assert layout.first("head").nozzle_count == 2
    assert layout.first("feeder_rail").slot_count == 12
    graph = build_scene(layout)
    assert graph is not None
    _ = SimContext(layout).world  # the engine accepts the layout


def test_repo_layout_loads() -> None:
    path = REPO_ROOT / "simlab_layouts" / "may_pnp_moi.yaml"
    layout = Layout.load(path)
    assert layout.first("work_area").model_source != "procedural"
    build_scene(layout)


def test_profile_page_button_generates(qtbot: QtBot, tmp_path: Path) -> None:
    store = ProfileStore(tmp_path / "profiles")
    store.save(example_gcode_profile("Máy A"))
    page = ProfilePage(store)
    qtbot.addWidget(page)
    layout = page.generate_models(tmp_path / "models", tmp_path / "may.yaml")
    assert layout is not None and layout.is_file()
    assert "Đã sinh 3 model" in page.status.text()


@pytest.mark.parametrize("name", ["aux", "con", "nul"])
def test_output_dir_avoids_reserved_names(name: str) -> None:
    profile = example_gcode_profile(name)
    from pnp_studio.config.profile_store import safe_file_stem

    assert safe_file_stem(profile.name) != name
