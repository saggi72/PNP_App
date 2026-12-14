"""Tests for the command line entry point."""
from __future__ import annotations

import pytest

from pnp_studio.__main__ import main


def test_version_flag_prints_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == "0.1.0"
