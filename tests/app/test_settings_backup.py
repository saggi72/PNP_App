"""Settings page, engineer PIN hashing and backup/restore of the user data."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest
from pytestqt.qtbot import QtBot

from pnp_app.backup import BackupError, create_backup, read_manifest, restore_backup
from pnp_app.pin import check_pin, hash_pin, uses_factory_pin, valid_pin, verify_pin
from pnp_app.prefs import UiPrefs, load_prefs
from pnp_app.ui.safety import AccessControl, Role
from pnp_app.ui.settings_page import SettingsPage
from pnp_studio.core.paths import user_data_dir


def test_pin_hash_round_trip(monkeypatch: pytest.MonkeyPatch) -> None:
    stored = hash_pin("246810")
    assert "246810" not in stored
    assert verify_pin("246810", stored) and not verify_pin("246811", stored)
    assert not verify_pin("1", "garbage")
    assert hash_pin("1111") != hash_pin("1111")  # salted
    monkeypatch.delenv("PNP_ENGINEER_PIN", raising=False)
    assert check_pin("1234", "") and uses_factory_pin("")
    assert not check_pin("1234", stored)
    assert not uses_factory_pin(stored)
    assert valid_pin("0000") and not valid_pin("12a4") and not valid_pin("123")


def test_access_uses_stored_hash() -> None:
    access = AccessControl()
    stored = hash_pin("9876")
    access.pin_hash = lambda: stored
    assert not access.unlock("1234")
    assert access.unlock("9876") and access.role is Role.ENGINEER


def _make_data(folder: Path) -> None:
    (folder / "profiles").mkdir(parents=True)
    (folder / "profiles" / "May A.yaml").write_text("name: May A\n", encoding="utf-8")
    (folder / "ui_prefs.yaml").write_text("dark_theme: true\n", encoding="utf-8")
    (folder / "backups").mkdir()
    (folder / "backups" / "old.zip").write_bytes(b"x")


def test_backup_and_restore(tmp_path: Path) -> None:
    source = tmp_path / "src"
    _make_data(source)
    archive = tmp_path / "b.zip"
    info = create_backup(source, archive)
    assert info.files == 2  # earlier backups are not included
    manifest, read = read_manifest(archive)
    assert manifest["format"] == "mspnp-user-backup" and read.files == 2
    target = tmp_path / "dst"
    target.mkdir()
    (target / "ui_prefs.yaml").write_text("dark_theme: false\n", encoding="utf-8")
    safety = restore_backup(archive, target)
    assert (target / "profiles" / "May A.yaml").read_text(encoding="utf-8") == "name: May A\n"
    assert "true" in (target / "ui_prefs.yaml").read_text(encoding="utf-8")
    with zipfile.ZipFile(safety) as zf:
        assert "ui_prefs.yaml" in zf.namelist()  # old data kept before overwrite


def _evil_zip(path: Path, name: str, manifest_name: str | None = None) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(name, "pwned")
        manifest = {"format": "mspnp-user-backup", "format_version": 1,
                    "files": [{"path": manifest_name or name, "size": 5, "sha256": "0"}]}
        zf.writestr("manifest.json", json.dumps(manifest))


@pytest.mark.parametrize("name", ["../evil.txt", "/abs.txt", "C:/x.txt", "a/../../b.txt", "a\\..\\b"])
def test_zip_slip_is_refused(tmp_path: Path, name: str) -> None:
    archive = tmp_path / "evil.zip"
    _evil_zip(archive, name)
    with pytest.raises(BackupError):
        restore_backup(archive, tmp_path / "dst")
    assert not (tmp_path / "evil.txt").exists()


def test_bad_archives_are_refused(tmp_path: Path) -> None:
    plain = tmp_path / "plain.zip"
    with zipfile.ZipFile(plain, "w") as zf:
        zf.writestr("a.txt", "x")
    with pytest.raises(BackupError, match="manifest"):
        read_manifest(plain)
    broken = tmp_path / "broken.zip"
    broken.write_bytes(b"not a zip")
    with pytest.raises(BackupError):
        read_manifest(broken)
    checksum = tmp_path / "sum.zip"
    _evil_zip(checksum, "ok.txt")
    target = tmp_path / "dst"
    with pytest.raises(BackupError, match="checksum"):
        restore_backup(checksum, target)
    assert not (target / "ok.txt").exists()  # nothing written


def test_settings_page(qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PNP_ENGINEER_PIN", raising=False)
    prefs = UiPrefs()
    page = SettingsPage(prefs)
    qtbot.addWidget(page)
    assert page.pin_warning.isVisibleTo(page)
    assert not page.change_pin("12", "12")
    assert not page.change_pin("5555", "5556")
    assert page.change_pin("5555", "5555")
    assert verify_pin("5555", load_prefs().engineer_pin_hash)
    assert "5555" not in (user_data_dir() / "ui_prefs.yaml").read_text(encoding="utf-8")
    assert not page.pin_warning.isVisibleTo(page)
    page.warn_ratio.setValue(25)
    assert load_prefs().maintenance_warn_ratio == pytest.approx(0.25)
    with qtbot.waitSignal(page.dark_theme_changed):
        page.check_dark.setChecked(True)
    archive = tmp_path / "out" / "b.zip"
    assert "Đã sao lưu" in page.backup_to(archive)
    page.confirm = lambda *_a: False
    assert not page.restore_from(archive)
    page.confirm = lambda *_a: True
    with qtbot.waitSignal(page.restored):
        assert page.restore_from(archive)
    assert not page.restore_from(tmp_path / "missing.zip")


def test_settings_in_window(qtbot: QtBot, base_layout) -> None:  # type: ignore[no-untyped-def]
    from pnp_app.ui.unified_window import UnifiedWindow

    window = UnifiedWindow(base_layout)
    qtbot.addWidget(window)
    try:
        window.settings_page.check_large.setChecked(True)
        assert window.prefs.large_font and window.font_button.isChecked()
        window.set_dark_theme(True)
        assert window.settings_page.check_dark.isChecked()
        window.settings_page.btn_profile.click()
        assert window.pages.currentWidget() is window.profile_page
    finally:
        window.close()
