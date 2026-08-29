"""Small immutable data-transfer models for the Phase 2 Excel pipeline."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum

type CanonicalValue = str | datetime | Decimal | None


class InvoiceType(StrEnum):
    """Invoice layouts currently supported by the application."""

    NORMAL = "NORMAL"
    POS = "POS"


class IssueSeverity(StrEnum):
    """Severity of a row-level validation issue."""

    ERROR = "ERROR"
    WARNING = "WARNING"


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """A privacy-safe validation message associated with an optional field."""

    severity: IssueSeverity
    code: str
    message: str
    field: str | None = None


@dataclass(frozen=True, slots=True)
class RowValidation:
    """Validation outcome for one physical worksheet row."""

    errors: tuple[ValidationIssue, ...] = ()
    warnings: tuple[ValidationIssue, ...] = ()

    @property
    def is_valid(self) -> bool:
        return not self.errors


@dataclass(frozen=True, slots=True)
class DetectedColumn:
    """A normalized source column and its optional canonical mapping."""

    excel_column: int
    excel_letter: str
    header: str
    audit_key: str
    canonical_field: str | None
    is_unknown: bool


@dataclass(frozen=True, slots=True)
class ParsedInvoiceRow:
    """Raw, normalized, unknown, and validation views of one source row."""

    source_row_number: int
    raw_data: Mapping[str, object]
    normalized_data: Mapping[str, CanonicalValue]
    present_fields: frozenset[str]
    unknown_data: Mapping[str, object]
    validation: RowValidation


@dataclass(frozen=True, slots=True)
class WorkbookPreview:
    """Result of detecting and parsing one workbook without writing to a database."""

    file_name: str
    sheet_name: str
    invoice_type: InvoiceType
    header_row: int
    workbook_epoch: datetime
    columns: tuple[DetectedColumn, ...]
    rows: tuple[ParsedInvoiceRow, ...]
    warnings: tuple[str, ...] = ()

    @property
    def normalized_headers(self) -> tuple[str, ...]:
        return tuple(column.header for column in self.columns)

    @property
    def unknown_headers(self) -> tuple[str, ...]:
        return tuple(column.header for column in self.columns if column.is_unknown)

    @property
    def present_fields(self) -> frozenset[str]:
        """Canonical fields physically present in the selected source sheet."""

        return frozenset(
            column.canonical_field for column in self.columns if column.canonical_field is not None
        )

    @property
    def total_rows(self) -> int:
        return len(self.rows)

    @property
    def valid_rows(self) -> int:
        return sum(row.validation.is_valid for row in self.rows)

    @property
    def rejected_rows(self) -> int:
        return self.total_rows - self.valid_rows
