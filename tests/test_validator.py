"""Friendly row validation behavior for Phase 2."""

from decimal import Decimal

import pytest

from invoice_manager.importers.exceptions import ValidationError
from invoice_manager.importers.models import IssueSeverity, ValidationIssue
from invoice_manager.importers.normalizer import CANONICAL_FIELDS
from invoice_manager.importers.validator import (
    raise_for_validation_errors,
    validate_invoice_row,
)


def _row(**overrides: object) -> dict[str, object]:
    data = dict.fromkeys(CANONICAL_FIELDS)
    data.update(
        {
            "invoice_number": "000001",
            "seller_tax_id": "0012345678",
            "seller_name": "Nhà cung cấp giả",
            "buyer_name": "Người mua giả",
            "currency": "VND",
            "total_amount": Decimal("100"),
        }
    )
    data.update(overrides)
    return data


def test_valid_row_has_no_errors() -> None:
    result = validate_invoice_row(_row())

    assert result.is_valid
    assert result.errors == ()


def test_missing_invoice_number_and_seller_are_errors() -> None:
    result = validate_invoice_row(_row(invoice_number=None, seller_tax_id=None, seller_name=None))

    assert not result.is_valid
    assert {issue.code for issue in result.errors} == {
        "missing_invoice_number",
        "missing_seller",
    }
    assert all(issue.message for issue in result.errors)


def test_seller_name_without_tax_id_is_valid_with_warning() -> None:
    result = validate_invoice_row(_row(seller_tax_id=None))

    assert result.is_valid
    assert "missing_seller_tax_id" in {issue.code for issue in result.warnings}


def test_missing_buyer_and_zero_total_are_warnings_not_errors() -> None:
    result = validate_invoice_row(
        _row(
            buyer_tax_id=None,
            buyer_name=None,
            buyer_citizen_id=None,
            total_amount=Decimal(0),
        )
    )

    assert result.is_valid
    assert {issue.code for issue in result.warnings} == {
        "missing_buyer",
        "zero_total_amount",
    }


def test_normalization_errors_reject_the_row_without_raw_value_in_message() -> None:
    parse_issue = ValidationIssue(
        severity=IssueSeverity.ERROR,
        code="invalid_amount",
        message='Giá trị ở cột "Tổng tiền thanh toán" không phải số hợp lệ.',
        field="total_amount",
    )

    result = validate_invoice_row(_row(total_amount=None), normalization_issues=[parse_issue])

    assert not result.is_valid
    assert result.errors == (parse_issue,)
    with pytest.raises(ValidationError, match="Tổng tiền thanh toán"):
        raise_for_validation_errors(result)


def test_raise_for_validation_errors_is_noop_for_valid_row() -> None:
    raise_for_validation_errors(validate_invoice_row(_row()))
