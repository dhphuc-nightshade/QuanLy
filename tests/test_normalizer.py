"""Value normalization tests, especially identifiers, dates, and exact money."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from openpyxl.utils.datetime import MAC_EPOCH, WINDOWS_EPOCH

from invoice_manager.importers.exceptions import ValueNormalizationError
from invoice_manager.importers.normalizer import (
    CANONICAL_FIELDS,
    normalize_amount,
    normalize_canonical_data,
    normalize_date,
    normalize_header,
    normalize_identifier,
    normalize_text,
)


def test_header_and_text_normalization_preserve_content_and_case() -> None:
    assert normalize_header("  MST người bán \n /  MST người xuất hàng  ") == (
        "MST người bán/MST người xuất hàng"
    )
    assert normalize_text("  Công ty\u00a0  Dữ Liệu Giả \n ") == "Công ty Dữ Liệu Giả"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("0012345678", "0012345678"),
        ("  000007  ", "000007"),
        ("1234567890.0", "1234567890"),
        (1234567890.0, "1234567890"),
        (Decimal("123456789012345678901234567890"), "123456789012345678901234567890"),
        (None, None),
        ("   ", None),
    ],
)
def test_identifier_normalization_preserves_text_and_removes_dot_zero_artifact(
    value: object,
    expected: str | None,
) -> None:
    assert normalize_identifier(value) == expected


def test_numeric_identifier_honors_excel_zero_mask() -> None:
    assert normalize_identifier(123.0, number_format="000000") == "000123"


@pytest.mark.parametrize("value", [True, float("nan"), float("inf"), "NaN", "-Infinity"])
def test_invalid_identifier_sentinels_are_rejected(value: object) -> None:
    with pytest.raises(ValueNormalizationError):
        normalize_identifier(value)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("12345678901234567890.123456"), Decimal("12345678901234567890.123456")),
        (1_234_567, Decimal("1234567")),
        (123.45, Decimal("123.45")),
        ("1,234,567.89", Decimal("1234567.89")),
        ("1.234.567,89", Decimal("1234567.89")),
        ("1\u00a0234\u00a0567,50", Decimal("1234567.50")),
        ("(1,234.50)", Decimal("-1234.50")),
        ("", None),
        (None, None),
    ],
)
def test_amount_normalization_is_decimal_and_locale_tolerant(
    value: object,
    expected: Decimal | None,
) -> None:
    assert normalize_amount(value) == expected


@pytest.mark.parametrize("value", [True, "abc", "1,2,3,4", float("nan"), float("inf")])
def test_invalid_amount_is_not_silently_changed_to_zero(value: object) -> None:
    with pytest.raises(ValueNormalizationError):
        normalize_amount(value)


def test_date_normalization_supports_objects_strings_and_both_excel_epochs() -> None:
    expected = datetime(2026, 8, 28)
    assert normalize_date(expected) == expected
    assert normalize_date(date(2026, 8, 28)) == expected
    assert normalize_date("28/08/2026") == expected
    assert normalize_date("28-08-2026") == expected
    assert normalize_date(1, epoch=WINDOWS_EPOCH) == datetime(1900, 1, 1)
    assert normalize_date(1, epoch=MAC_EPOCH) == datetime(1904, 1, 2)


@pytest.mark.parametrize("value", [True, "31/02/2026", float("nan")])
def test_invalid_date_is_rejected(value: object) -> None:
    with pytest.raises(ValueNormalizationError):
        normalize_date(value)


def test_canonical_normalization_has_explicit_null_for_every_absent_field() -> None:
    normalized, issues = normalize_canonical_data({"invoice_number": "000001"})

    assert tuple(normalized) == CANONICAL_FIELDS
    assert normalized["invoice_number"] == "000001"
    assert normalized["currency"] == "VND"
    assert all(
        normalized[field] is None
        for field in CANONICAL_FIELDS
        if field not in {"invoice_number", "currency"}
    )
    assert issues == ()


def test_blank_currency_defaults_to_vnd() -> None:
    normalized, issues = normalize_canonical_data({"currency": "   "})

    assert normalized["currency"] == "VND"
    assert issues == ()


def test_cell_normalization_error_becomes_privacy_safe_issue() -> None:
    normalized, issues = normalize_canonical_data(
        {"issued_at": "không hợp lệ", "total_amount": "không phải số"}
    )

    assert normalized["issued_at"] is None
    assert normalized["total_amount"] is None
    assert {issue.code for issue in issues} == {"invalid_date", "invalid_amount"}
    assert all("không hợp lệ" not in issue.message for issue in issues)
