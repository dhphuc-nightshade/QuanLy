"""Canonical header and value normalization for invoice workbooks."""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Mapping
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation

from openpyxl.utils.datetime import WINDOWS_EPOCH, from_excel

from invoice_manager.importers.exceptions import ValueNormalizationError
from invoice_manager.importers.models import (
    CanonicalValue,
    IssueSeverity,
    ValidationIssue,
)

COLUMN_MAP: dict[str, str] = {
    "Ký hiệu mẫu số": "form_symbol",
    "Ký hiệu hóa đơn": "invoice_symbol",
    "Số hóa đơn": "invoice_number",
    "Ngày lập": "issued_at",
    "MST người bán/MST người xuất hàng": "seller_tax_id",
    "Tên người bán/Tên người xuất hàng": "seller_name",
    "Địa chỉ người bán": "seller_address",
    "MST người mua/MST người nhận hàng": "buyer_tax_id",
    "Tên người mua/Tên người nhận hàng": "buyer_name",
    "Địa chỉ người mua": "buyer_address",
    "Căn cước công dân": "buyer_citizen_id",
    "Tổng tiền chưa thuế": "subtotal",
    "Tổng tiền thuế": "tax_amount",
    "Tổng tiền chiết khấu thương mại": "discount_amount",
    "Tổng tiền phí": "fee_amount",
    "Tổng tiền thanh toán": "total_amount",
    "Đơn vị tiền tệ": "currency",
    "Tỷ giá": "exchange_rate",
    "Trạng thái hóa đơn": "invoice_status",
    "Kết quả kiểm tra hóa đơn": "check_result",
}

CANONICAL_FIELDS: tuple[str, ...] = tuple(dict.fromkeys(COLUMN_MAP.values()))
IDENTIFIER_FIELDS = frozenset(
    {
        "form_symbol",
        "invoice_symbol",
        "invoice_number",
        "seller_tax_id",
        "buyer_tax_id",
        "buyer_citizen_id",
    }
)
AMOUNT_FIELDS = frozenset(
    {
        "subtotal",
        "tax_amount",
        "discount_amount",
        "fee_amount",
        "total_amount",
        "exchange_rate",
    }
)
TEXT_FIELDS = frozenset(set(CANONICAL_FIELDS) - IDENTIFIER_FIELDS - AMOUNT_FIELDS - {"issued_at"})
FIELD_LABELS = {field: header for header, field in COLUMN_MAP.items()}
DEFAULT_CURRENCY = "VND"

_WHITESPACE_RE = re.compile(r"\s+")
_IDENTIFIER_FLOAT_ARTIFACT_RE = re.compile(r"([+-]?\d+)\.0+")
_DATE_FORMATS = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d/%m/%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%d-%m-%Y %H:%M",
    "%d-%m-%Y %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d %H:%M:%S",
)


def normalize_text(value: object, *, collapse_whitespace: bool = True) -> str | None:
    """Normalize Unicode and whitespace while preserving the source's letter case."""

    if value is None:
        return None
    text_value = unicodedata.normalize("NFKC", str(value)).strip()
    if collapse_whitespace:
        text_value = _WHITESPACE_RE.sub(" ", text_value)
    return text_value or None


def normalize_header(value: object) -> str:
    """Normalize a header, including newlines and spacing around slash separators."""

    text_value = normalize_text(value)
    if text_value is None:
        return ""
    return re.sub(r"\s*/\s*", "/", text_value)


def header_lookup_key(value: object) -> str:
    """Return a case-insensitive lookup key for one normalized header."""

    return normalize_header(value).casefold()


NORMALIZED_COLUMN_MAP = {header_lookup_key(header): field for header, field in COLUMN_MAP.items()}
STT_HEADER_KEY = header_lookup_key("STT")


def is_blank(value: object) -> bool:
    """Treat null and Unicode-whitespace-only strings as blank."""

    return value is None or (isinstance(value, str) and normalize_text(value) is None)


def _as_finite_decimal(value: int | float | Decimal) -> Decimal:
    if isinstance(value, bool):
        raise ValueNormalizationError("Giá trị boolean không phải là số hợp lệ.")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueNormalizationError("Giá trị số không hữu hạn.")
    decimal_value = value if isinstance(value, Decimal) else Decimal(str(value))
    if not decimal_value.is_finite():
        raise ValueNormalizationError("Giá trị số không hữu hạn.")
    return decimal_value


def _identifier_zero_mask_width(number_format: str | None) -> int | None:
    if not number_format:
        return None
    first_section = number_format.split(";", maxsplit=1)[0].strip()
    first_section = re.sub(r"\[[^]]+\]", "", first_section)
    return len(first_section) if re.fullmatch(r"0+", first_section) else None


def _decimal_as_plain_text(value: Decimal) -> str:
    text_value = format(value, "f")
    if "." in text_value:
        text_value = text_value.rstrip("0").rstrip(".")
    return text_value


def normalize_identifier(value: object, *, number_format: str | None = None) -> str | None:
    """Normalize an identifier as text without discarding source leading zeroes."""

    if is_blank(value):
        return None
    if isinstance(value, bool):
        raise ValueNormalizationError("Giá trị boolean không phải là định danh hợp lệ.")
    if isinstance(value, (int, float, Decimal)):
        decimal_value = _as_finite_decimal(value)
        integral = decimal_value == decimal_value.to_integral_value()
        if integral:
            plain = format(decimal_value, "f").split(".", maxsplit=1)[0]
            zero_width = _identifier_zero_mask_width(number_format)
            if zero_width and not plain.startswith("-"):
                return plain.zfill(zero_width)
            return plain
        return _decimal_as_plain_text(decimal_value)

    text_value = normalize_text(value)
    if text_value is None:
        return None
    if text_value.casefold() in {
        "nan",
        "+nan",
        "-nan",
        "inf",
        "+inf",
        "-inf",
        "infinity",
        "+infinity",
        "-infinity",
    }:
        raise ValueNormalizationError("Giá trị không hữu hạn không phải định danh hợp lệ.")
    artifact = _IDENTIFIER_FLOAT_ARTIFACT_RE.fullmatch(text_value)
    return artifact.group(1) if artifact else text_value


def _normalize_number_string(value: str) -> str:
    compact = _WHITESPACE_RE.sub("", unicodedata.normalize("NFKC", value).strip())
    if not compact:
        raise ValueNormalizationError("Giá trị số trống.")

    negative_parentheses = compact.startswith("(") and compact.endswith(")")
    if negative_parentheses:
        compact = compact[1:-1]
    if not re.fullmatch(r"[+-]?\d+(?:[.,]\d+)*", compact):
        raise ValueNormalizationError("Giá trị không có định dạng số được hỗ trợ.")

    sign = ""
    if compact[0] in "+-":
        sign, compact = compact[0], compact[1:]
    if negative_parentheses:
        if sign:
            raise ValueNormalizationError("Giá trị số có dấu không hợp lệ.")
        sign = "-"

    dot_count = compact.count(".")
    comma_count = compact.count(",")
    if dot_count and comma_count:
        decimal_separator = "." if compact.rfind(".") > compact.rfind(",") else ","
        thousands_separator = "," if decimal_separator == "." else "."
        integer_part, fractional_part = compact.rsplit(decimal_separator, maxsplit=1)
        groups = integer_part.split(thousands_separator)
        if (
            not fractional_part.isdigit()
            or not groups[0].isdigit()
            or any(len(group) != 3 or not group.isdigit() for group in groups[1:])
        ):
            raise ValueNormalizationError("Dấu phân cách trong giá trị số không hợp lệ.")
        compact = "".join(groups) + "." + fractional_part
    elif dot_count or comma_count:
        separator = "." if dot_count else ","
        groups = compact.split(separator)
        if any(not group.isdigit() for group in groups):
            raise ValueNormalizationError("Dấu phân cách trong giá trị số không hợp lệ.")
        if len(groups) > 2:
            if all(len(group) == 3 for group in groups[1:]):
                compact = "".join(groups)
            elif all(len(group) == 3 for group in groups[1:-1]):
                compact = "".join(groups[:-1]) + "." + groups[-1]
            else:
                raise ValueNormalizationError("Dấu phân cách trong giá trị số không hợp lệ.")
        elif len(groups[1]) == 3:
            compact = "".join(groups)
        else:
            compact = groups[0] + "." + groups[1]

    return sign + compact


def normalize_amount(value: object) -> Decimal | None:
    """Parse an Excel or localized numeric value into an exact finite Decimal."""

    if is_blank(value):
        return None
    if isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
        return _as_finite_decimal(value)
    if isinstance(value, bool):
        raise ValueNormalizationError("Giá trị boolean không phải là số hợp lệ.")
    if isinstance(value, str):
        try:
            decimal_value = Decimal(_normalize_number_string(value))
        except InvalidOperation as exc:
            raise ValueNormalizationError("Giá trị không phải là số hợp lệ.") from exc
        if not decimal_value.is_finite():
            raise ValueNormalizationError("Giá trị số không hữu hạn.")
        return decimal_value
    raise ValueNormalizationError("Kiểu dữ liệu không phải là số hợp lệ.")


def normalize_date(
    value: object,
    *,
    epoch: datetime = WINDOWS_EPOCH,
) -> datetime | None:
    """Parse common Vietnamese dates and Excel serials using the workbook epoch."""

    if is_blank(value):
        return None
    if isinstance(value, bool):
        raise ValueNormalizationError("Giá trị boolean không phải là ngày hợp lệ.")
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, time.min)
    if isinstance(value, (int, float, Decimal)):
        serial = _as_finite_decimal(value)
        try:
            converted = from_excel(float(serial), epoch=epoch)
        except (OverflowError, TypeError, ValueError) as exc:
            raise ValueNormalizationError("Excel date serial không hợp lệ.") from exc
        if isinstance(converted, datetime):
            return converted
        if isinstance(converted, date):
            return datetime.combine(converted, time.min)
        raise ValueNormalizationError("Excel date serial không chứa ngày hợp lệ.")
    if not isinstance(value, str):
        raise ValueNormalizationError("Kiểu dữ liệu ngày không được hỗ trợ.")

    text_value = normalize_text(value)
    if text_value is None:
        return None
    iso_value = text_value[:-1] + "+00:00" if text_value.endswith("Z") else text_value
    try:
        return datetime.fromisoformat(iso_value)
    except ValueError:
        pass
    for date_format in _DATE_FORMATS:
        try:
            return datetime.strptime(text_value, date_format)
        except ValueError:
            continue
    raise ValueNormalizationError("Không nhận diện được định dạng ngày.")


def normalize_canonical_data(
    raw_data: Mapping[str, object],
    *,
    number_formats: Mapping[str, str | None] | None = None,
    epoch: datetime = WINDOWS_EPOCH,
) -> tuple[dict[str, CanonicalValue], tuple[ValidationIssue, ...]]:
    """Normalize a mapped source row and retain explicit nulls for absent fields."""

    normalized: dict[str, CanonicalValue] = {field: None for field in CANONICAL_FIELDS}
    issues: list[ValidationIssue] = []
    formats = number_formats or {}

    for field in CANONICAL_FIELDS:
        value = raw_data.get(field)
        try:
            if field in IDENTIFIER_FIELDS:
                normalized[field] = normalize_identifier(
                    value,
                    number_format=formats.get(field),
                )
            elif field in AMOUNT_FIELDS:
                normalized[field] = normalize_amount(value)
            elif field == "issued_at":
                normalized[field] = normalize_date(value, epoch=epoch)
            elif field in TEXT_FIELDS:
                normalized[field] = normalize_text(value)
        except ValueNormalizationError:
            label = FIELD_LABELS[field]
            if field == "issued_at":
                message = f'Không thể đọc ngày ở cột "{label}".'
                code = "invalid_date"
            elif field in AMOUNT_FIELDS:
                message = f'Giá trị ở cột "{label}" không phải số hợp lệ.'
                code = "invalid_amount"
            else:
                message = f'Giá trị ở cột "{label}" không phải định danh hợp lệ.'
                code = "invalid_identifier"
            issues.append(
                ValidationIssue(
                    severity=IssueSeverity.ERROR,
                    code=code,
                    message=message,
                    field=field,
                )
            )

    if normalized.get("currency") is None:
        normalized["currency"] = DEFAULT_CURRENCY

    return normalized, tuple(issues)
