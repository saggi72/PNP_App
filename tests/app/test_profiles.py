"""Tests of machine profiles: model, dialect regexes, store, SimLab default and switching."""
from __future__ import annotations

import re
import threading
from pathlib import Path

import pytest
import yaml
from pytestqt.qtbot import QtBot

from pnp_app.machine_setup import build_machine, simlab_profile
from pnp_app.prefs import load_prefs
from pnp_app.ui.safety import Role
from pnp_app.ui.unified_window import UnifiedWindow
from pnp_simlab.model.layout import Layout
from pnp_simlab.servers.line_server import SimContext
from pnp_studio.config.profile import SIMLAB_PROFILE_NAME, example_gcode_profile
from pnp_studio.config.profile_store import (
    ProfileStore,
    dump_profile,
    parse_profile,
    safe_file_stem,
)
from pnp_studio.core.errors import PnpError
from pnp_studio.hal.dialects import DIALECTS, checksum, with_line_number
from pnp_studio.hal.gcode_driver import GcodeMotionDriver


def test_example_profile_builds_a_valid_config() -> None:
    for flavor in ("marlin", "duet", "grbl"):
        cfg = example_gcode_profile(flavor=flavor).to_machine_config()  # type: ignore[arg-type]
        assert cfg.motion.driver == "gcode"
        assert cfg.gcode.home_cmd == DIALECTS[flavor].home_cmd  # type: ignore[index]
        assert set(cfg.actuators) >= {"pump", "n1_vac"}


def test_marlin_position_regex_reads_every_axis() -> None:
    regex = DIALECTS["marlin"].position_regex(["X", "Y", "Z", "A"])
    match = re.search(regex, "X:10.50 Y:-2.00 Z:0.00 A:90.0 E:0.00 Count X:840 Y:0 Z:0")
    assert match is not None
    assert match.group("X") == "10.50" and match.group("Y") == "-2.00" and match.group("A") == "90.0"
    assert re.search(regex, "ok") is None


def test_grbl_position_regex_reads_status_report() -> None:
    regex = DIALECTS["grbl"].position_regex(["X", "Y", "Z"])
    match = re.search(regex, "<Idle|MPos:1.000,2.500,-3.000|FS:0,0>")
    assert match is not None and match.group("Z") == "-3.000"


def test_checksum_and_line_numbers() -> None:
    assert checksum("N1 G28") == checksum("N1 G28")
    line = with_line_number("G28", 7)
    assert line.startswith("N7 G28*")
    assert int(line.split("*")[1]) == checksum("N7 G28")


def test_profile_validation_reports_bad_references() -> None:
    data = example_gcode_profile().model_dump(mode="json")
    data["nozzles"][0]["vacuum_output"] = "missing"
    with pytest.raises(PnpError, match="unknown output"):
        parse_profile(yaml.safe_dump(data, allow_unicode=True))


def test_reserved_windows_names_are_avoided() -> None:
    for name in ("aux", "CON", "nul", "com1", "LPT3"):
        assert safe_file_stem(name).startswith("p_")
    assert safe_file_stem("Máy PnP Đẹp") == "may_pnp_dep"


def test_store_crud_import_export(tmp_path: Path) -> None:
    store = ProfileStore(tmp_path / "profiles")
    store.save(example_gcode_profile("A"))
    assert store.names() == ["A"]
    store.duplicate("A", "B")
    with pytest.raises(PnpError):
        store.duplicate("A", "B")
    assert store.names() == ["A", "B"]
    backup = store.save(store.load("A"))
    assert backup is not None and backup.is_file()
    out = store.export_file("B", tmp_path / "b.yaml")
    store.delete("B")
    assert store.names() == ["A"]
    assert store.import_file(out).name == "B"
    assert store.names() == ["A", "B"]


def test_migration_from_unversioned_file(tmp_path: Path) -> None:
    text = dump_profile(example_gcode_profile("Cũ")).replace("schema_version: 1\n", "")
    assert parse_profile(text).schema_version == 1


def test_simlab_profile_round_trips(base_layout: Layout) -> None:
    context = SimContext(base_layout)
    profile = simlab_profile(context)
    assert profile.name == SIMLAB_PROFILE_NAME and profile.driver == "sim"
    assert parse_profile(dump_profile(profile)) == profile
    driver, cfg = build_machine(example_gcode_profile(), context)
    assert isinstance(driver, GcodeMotionDriver)
    assert cfg.motion.port == "COM3"


@pytest.fixture()
def window(qtbot: QtBot, base_layout: Layout) -> UnifiedWindow:
    main = UnifiedWindow(base_layout)
    qtbot.addWidget(main)
    return main


def test_window_starts_on_simlab_profile(window: UnifiedWindow) -> None:
    assert window.profile.name == SIMLAB_PROFILE_NAME
    assert SIMLAB_PROFILE_NAME in window.profile_store.names()
    assert not window.profile_combo.isEnabled()  # operators cannot switch
    window.access.unlock("1234")
    assert window.profile_combo.isEnabled()


def test_switch_profile_disconnects_and_is_remembered(
    window: UnifiedWindow, qtbot: QtBot, base_layout: Layout
) -> None:
    window._confirm = lambda _t, _x: True  # type: ignore[method-assign]
    window.profile_store.save(example_gcode_profile("Máy thật"))
    window.controller.connect()
    qtbot.waitUntil(lambda: window.controller.state.value == "CONNECTED", timeout=5000)
    with qtbot.waitSignal(window.profile_switched, timeout=10000):
        assert window.request_profile("Máy thật")
    assert window.controller.state.value == "DISCONNECTED"
    assert isinstance(window.controller.driver, GcodeMotionDriver)
    assert window.driver is window.controller.driver
    assert load_prefs().active_profile == "Máy thật"
    with qtbot.waitSignal(window.profile_switched, timeout=10000):
        assert window.switch_profile(SIMLAB_PROFILE_NAME)
    assert window.controller.config.name == window.cfg.name


def test_profile_page_create_and_delete(window: UnifiedWindow) -> None:
    page = window.profile_page
    page.ask_text = lambda _t, _l, _d: "Máy B"
    page.confirm = lambda _t, _x: True
    assert page.create() == "Máy B"
    assert "Máy B" in window.profile_store.names()
    assert window.profile_combo.findText("Máy B") >= 0
    page.editor.setPlainText("name: [broken")
    assert not page.save()
    assert "Không lưu được" in page.status.text()
    assert page.delete()
    assert "Máy B" not in window.profile_store.names()


def test_profile_page_is_engineer_only(window: UnifiedWindow) -> None:
    assert window.access.role is Role.OPERATOR
    assert not window.access.can_open("Hồ sơ máy")


def test_switch_to_other_axes_rebuilds_axis_ui(window: UnifiedWindow, qtbot: QtBot) -> None:
    profile = example_gcode_profile("Ba trục")
    profile.axes = [axis for axis in profile.axes if axis.name in ("X", "Y", "Z1", "R1")]
    profile.nozzles = profile.nozzles[:1]
    window.profile_store.save(profile)
    old_machine_page = window.machine_page
    before = set(window.header_position_labels)
    with qtbot.waitSignal(window.profile_switched, timeout=10000):
        assert window.switch_profile("Ba trục")
    names = [axis.name for axis in window.cfg.axes]
    assert set(window.header_position_labels) == set(names) != before
    assert set(window.position_labels) == set(names)
    assert window.machine_page is not old_machine_page
    assert window.pages.indexOf(window.machine_page) >= 0
    assert window.pages.count() == window.sidebar.count()
    assert "dựng lại bảng trục" in window.message_label.text()
    window._on_position_changed({"X": 5.0, "Y": 6.0, "Z1": 0.0, "R1": 0.0})
    assert "5.000" in window.header_position_labels["X"].text()
    window.open_page("Máy")
    assert window.pages.currentWidget() is window.machine_page


def test_switch_runs_off_the_ui_thread_and_locks_controls(window: UnifiedWindow, qtbot: QtBot) -> None:
    window.profile_store.save(example_gcode_profile("Máy B"))
    window.access.unlock("1234")
    blocker = threading.Event()
    window.controller._submit(lambda: blocker.wait(5))  # keep the worker busy
    assert window.switch_profile("Máy B")  # returns at once
    assert window.profile_switching
    assert not window.operation_page.btn_connect.isEnabled()
    assert not window.profile_combo.isEnabled()
    assert "Đang chuyển" in window.message_label.text()
    assert not window.switch_profile(SIMLAB_PROFILE_NAME)  # one switch at a time
    assert window.cancel_profile_switch()  # not started yet: cancelled
    blocker.set()
    qtbot.waitUntil(lambda: not window.profile_switching, timeout=5000)
    assert window.profile.name == SIMLAB_PROFILE_NAME
    assert window.operation_page.btn_connect.isEnabled()
    assert "Không đổi được" in window.message_label.text()


def test_serial_port_change_is_async(window: UnifiedWindow, qtbot: QtBot) -> None:
    window.profile_store.save(example_gcode_profile("Máy C"))
    with qtbot.waitSignal(window.profile_switched, timeout=10000):
        window.switch_profile("Máy C")
    with qtbot.waitSignal(window.profile_switched, timeout=10000):
        assert window.set_serial_port("COM9", 250000)
    assert window.profile.serial.port == "COM9"
    assert window.profile_store.load("Máy C").serial.baud == 250000
    assert "COM9" in window.message_label.text()
