"""Row-level Phase 2 validation with friendly Vietnamese messages."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal

from invoice_manager.importers.exceptions import ValidationError
from invoice_manager.importers.models import (
    CanonicalValue,
    IssueSeverity,
    RowValidation,
    ValidationIssue,
)


def _issue(
    severity: IssueSeverity,
    code: str,
    message: str,
    field: str | None = None,
) -> ValidationIssue:
    return ValidationIssue(severity=severity, code=code, message=message, field=field)


def validate_invoice_row(
    data: Mapping[str, CanonicalValue],
    *,
    normalization_issues: Sequence[ValidationIssue] = (),
) -> RowValidation:
    """Validate one canonical invoice row without aborting the surrounding workbook."""

    errors = [issue for issue in normalization_issues if issue.severity is IssueSeverity.ERROR]
    warnings = [issue for issue in normalization_issues if issue.severity is IssueSeverity.WARNING]
    invalid_fields = {issue.field for issue in errors}

    if data.get("invoice_number") is None and "invoice_number" not in invalid_fields:
        errors.append(
            _issue(
                IssueSeverity.ERROR,
                "missing_invoice_number",
                "Thiếu số hóa đơn.",
                "invoice_number",
            )
        )
    if data.get("seller_tax_id") is None and data.get("seller_name") is None:
        errors.append(
            _issue(
                IssueSeverity.ERROR,
                "missing_seller",
                "Thiếu thông tin người bán (MST hoặc tên người bán).",
            )
        )
    elif data.get("seller_tax_id") is None and "seller_tax_id" not in invalid_fields:
        warnings.append(
            _issue(
                IssueSeverity.WARNING,
                "missing_seller_tax_id",
                "Thiếu MST người bán; hóa đơn cần được kiểm tra.",
                "seller_tax_id",
            )
        )

    if all(data.get(field) is None for field in ("buyer_tax_id", "buyer_name", "buyer_citizen_id")):
        warnings.append(
            _issue(
                IssueSeverity.WARNING,
                "missing_buyer",
                "Thiếu thông tin người mua.",
            )
        )
    if data.get("total_amount") == Decimal(0):
        warnings.append(
            _issue(
                IssueSeverity.WARNING,
                "zero_total_amount",
                "Tổng tiền thanh toán bằng 0.",
                "total_amount",
            )
        )

    return RowValidation(errors=tuple(errors), warnings=tuple(warnings))


def raise_for_validation_errors(validation: RowValidation) -> None:
    """Raise a domain error when a caller explicitly requires a valid row."""

    if validation.errors:
        raise ValidationError("; ".join(issue.message for issue in validation.errors))
