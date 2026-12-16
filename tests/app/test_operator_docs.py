"""The operator guide stays in step with the error catalog and links valid files."""
from __future__ import annotations

from pathlib import Path

from pnp_studio.core.errors import ERROR_CATALOG

ROOT = Path(__file__).resolve().parents[2]
GUIDE = ROOT / "HUONG_DAN_VAN_HANH.md"
COMMISSIONING = ROOT / "docs" / "user" / "dua_may_that_vao_su_dung.md"


def test_every_error_code_is_documented_with_its_title() -> None:
    text = GUIDE.read_text(encoding="utf-8")
    for code, info in ERROR_CATALOG.items():
        line = next((row for row in text.splitlines() if row.startswith(f"| {code.value} |")), "")
        assert line, f"{code.value} missing from the guide"
        assert info.title_vi.split()[0].lower() in line.lower()


def test_guide_links_exist() -> None:
    assert COMMISSIONING.is_file()
    text = GUIDE.read_text(encoding="utf-8")
    assert "docs/user/dua_may_that_vao_su_dung.md" in text
    assert "docs/user/unified_app.md" in text


def test_commissioning_lists_every_dialect_command() -> None:
    from pnp_studio.hal.dialects import DIALECTS

    text = COMMISSIONING.read_text(encoding="utf-8")
    for dialect in DIALECTS.values():
        for command in (dialect.firmware_cmd, dialect.home_cmd, dialect.wait_cmd, dialect.position_cmd):
            assert f"`{command}`" in text
