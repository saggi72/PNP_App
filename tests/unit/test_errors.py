"""Tests for the error catalog and PnpError."""
from __future__ import annotations

import pytest

from pnp_studio.core.errors import ERROR_CATALOG, ErrorCode, ErrorInfo, PnpError


def test_every_error_code_has_catalog_entry() -> None:
    for code in ErrorCode:
        assert code in ERROR_CATALOG, f"missing catalog entry for {code}"


def test_catalog_entries_have_all_fields() -> None:
    for info in ERROR_CATALOG.values():
        assert isinstance(info, ErrorInfo)
        assert info.title_vi
        assert info.title_en
        assert info.cause_vi
        assert info.fix_vi


def test_error_code_values_are_strings() -> None:
    assert ErrorCode.CONNECT_FAILED == "E101"
    assert ErrorCode.INTERNAL == "E902"


def test_pnp_error_str_starts_with_code_and_title() -> None:
    err = PnpError(ErrorCode.CONNECT_FAILED, "COM3")
    assert str(err).startswith("E101: ")
    assert "COM3" in str(err)
    assert err.code is ErrorCode.CONNECT_FAILED
    assert err.detail == "COM3"


def test_pnp_error_without_detail() -> None:
    err = PnpError(ErrorCode.INTERNAL)
    assert str(err) == f"E902: {ERROR_CATALOG[ErrorCode.INTERNAL].title_en}"


def test_pnp_error_is_exception() -> None:
    with pytest.raises(PnpError) as excinfo:
        raise PnpError(ErrorCode.SOFT_LIMIT, "X=500")
    assert excinfo.value.code is ErrorCode.SOFT_LIMIT
