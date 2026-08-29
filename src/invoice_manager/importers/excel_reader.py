"""Safe read-only extraction of normalized invoice rows from `.xlsx` workbooks."""

from __future__ import annotations

import warnings
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException

from invoice_manager.importers.detector import detect_header_row, detect_invoice_type
from invoice_manager.importers.exceptions import (
    AmbiguousWorksheetError,
    DuplicateHeaderError,
    HeaderNotFoundError,
    UnsupportedWorkbookError,
)
from invoice_manager.importers.models import (
    DetectedColumn,
    ParsedInvoiceRow,
    WorkbookPreview,
)
from invoice_manager.importers.normalizer import (
    NORMALIZED_COLUMN_MAP,
    STT_HEADER_KEY,
    header_lookup_key,
    is_blank,
    normalize_canonical_data,
    normalize_header,
)
from invoice_manager.importers.validator import validate_invoice_row

type ExcelSource = str | Path | bytes | bytearray | BinaryIO


@dataclass(frozen=True, slots=True)
class _SheetCandidate:
    name: str
    index: int
    state: str
    header_row: int
    rows_before_header: tuple[tuple[object, ...], ...]


@dataclass(frozen=True, slots=True)
class _CellSnapshot:
    value: object
    number_format: str | None


@dataclass(frozen=True, slots=True)
class _SourceRow:
    row_number: int
    cells: tuple[_CellSnapshot, ...]


def _copy_file_like(source: BinaryIO) -> BytesIO:
    original_position: int | None
    try:
        original_position = source.tell()
    except (AttributeError, OSError):
        original_position = None
    try:
        with suppress(AttributeError, OSError):
            source.seek(0)
        payload = source.read()
    finally:
        if original_position is not None:
            with suppress(AttributeError, OSError):
                source.seek(original_position)
    if not isinstance(payload, bytes):
        raise UnsupportedWorkbookError("File tải lên không chứa dữ liệu nhị phân hợp lệ.")
    return BytesIO(payload)


def _prepare_source(source: ExcelSource, file_name: str | None) -> tuple[object, str]:
    if isinstance(source, (str, Path)):
        path = Path(source)
        return path, file_name or path.name
    if isinstance(source, (bytes, bytearray)):
        return BytesIO(bytes(source)), file_name or "uploaded.xlsx"
    inferred_name = Path(str(getattr(source, "name", "uploaded.xlsx"))).name
    return _copy_file_like(source), file_name or inferred_name


def _open_workbook(source: object):  # type: ignore[no-untyped-def]
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings(
                "ignore",
                message=r"Workbook contains no default style, apply openpyxl's default",
                category=UserWarning,
                module=r"openpyxl\.styles\.stylesheet",
            )
            return load_workbook(
                source,
                read_only=True,
                data_only=True,
                keep_links=False,
            )
    except (
        BadZipFile,
        EOFError,
        InvalidFileException,
        KeyError,
        OSError,
        ParseError,
        ValueError,
    ) as exc:
        raise UnsupportedWorkbookError(
            "Không thể đọc file: đây không phải workbook .xlsx hợp lệ hoặc file đã bị hỏng."
        ) from exc


def _scan_candidates(workbook, max_header_rows: int) -> list[_SheetCandidate]:  # type: ignore[no-untyped-def]
    candidates: list[_SheetCandidate] = []
    for index, worksheet in enumerate(workbook.worksheets):
        # Some tax-channel exports declare A1:A1 despite containing a full table.
        # Read-only openpyxl trusts that metadata until dimensions are recalculated.
        if (worksheet.max_row or 0) <= 1 or (worksheet.max_column or 0) <= 1:
            worksheet.reset_dimensions()
            worksheet.calculate_dimension(force=True)
        scan_end = min(worksheet.max_row or 0, max_header_rows)
        if scan_end < 1:
            continue
        rows = tuple(
            tuple(cell.value for cell in row)
            for row in worksheet.iter_rows(min_row=1, max_row=scan_end)
        )
        try:
            header_row = detect_header_row(rows, max_rows=max_header_rows)
        except HeaderNotFoundError:
            continue
        candidates.append(
            _SheetCandidate(
                name=worksheet.title,
                index=index,
                state=worksheet.sheet_state,
                header_row=header_row,
                rows_before_header=rows[: header_row - 1],
            )
        )
    return candidates


def _select_candidate(workbook, max_header_rows: int) -> _SheetCandidate:  # type: ignore[no-untyped-def]
    candidates = _scan_candidates(workbook, max_header_rows)
    if not candidates:
        raise HeaderNotFoundError()
    if len(candidates) > 1:
        names = ", ".join(candidate.name for candidate in candidates)
        raise AmbiguousWorksheetError(
            f"Workbook chứa nhiều sheet có bảng hóa đơn ({names}); không thể tự chọn an toàn."
        )
    return candidates[0]


def _snapshot_rows(  # type: ignore[no-untyped-def]
    worksheet,
    header_row: int,
) -> tuple[tuple[_CellSnapshot, ...], tuple[_SourceRow, ...]]:
    max_column = worksheet.max_column or 0
    if max_column < 1:
        raise HeaderNotFoundError()
    header_cells = next(
        worksheet.iter_rows(
            min_row=header_row,
            max_row=header_row,
            min_col=1,
            max_col=max_column,
        )
    )
    header = tuple(
        _CellSnapshot(value=cell.value, number_format=cell.number_format) for cell in header_cells
    )

    rows: list[_SourceRow] = []
    max_row = worksheet.max_row or header_row
    for row_number, cells in enumerate(
        worksheet.iter_rows(
            min_row=header_row + 1,
            max_row=max_row,
            min_col=1,
            max_col=max_column,
        ),
        start=header_row + 1,
    ):
        snapshots = tuple(
            _CellSnapshot(value=cell.value, number_format=cell.number_format) for cell in cells
        )
        if any(not is_blank(cell.value) for cell in snapshots):
            rows.append(_SourceRow(row_number=row_number, cells=snapshots))
    return header, tuple(rows)


def _build_columns(
    header: Sequence[_CellSnapshot],
    rows: Sequence[_SourceRow],
) -> tuple[tuple[DetectedColumn, ...], tuple[str, ...]]:
    columns: list[DetectedColumn] = []
    warnings_found: list[str] = []
    canonical_sources: dict[str, str] = {}
    audit_keys: set[str] = set()

    for zero_index, header_cell in enumerate(header):
        excel_column = zero_index + 1
        excel_letter = get_column_letter(excel_column)
        normalized_header = normalize_header(header_cell.value)
        has_data = any(
            zero_index < len(row.cells) and not is_blank(row.cells[zero_index].value)
            for row in rows
        )
        if not normalized_header and not has_data:
            continue
        if not normalized_header:
            normalized_header = f"Cột không tiêu đề {excel_letter}"
            warnings_found.append(
                f"Cột {excel_letter} có dữ liệu nhưng không có tiêu đề; "
                "dữ liệu được giữ để kiểm tra."
            )

        lookup_key = header_lookup_key(normalized_header)
        canonical_field = NORMALIZED_COLUMN_MAP.get(lookup_key)
        if canonical_field is not None:
            previous_source = canonical_sources.get(canonical_field)
            if previous_source is not None:
                raise DuplicateHeaderError(
                    "Hai cột nguồn cùng ánh xạ vào một trường dữ liệu: "
                    f'"{previous_source}" và "{normalized_header}".'
                )
            canonical_sources[canonical_field] = normalized_header

        is_unknown = canonical_field is None and lookup_key != STT_HEADER_KEY
        audit_key = normalized_header
        if audit_key.casefold() in audit_keys:
            audit_key = f"{normalized_header} [{excel_letter}]"
        audit_keys.add(audit_key.casefold())
        columns.append(
            DetectedColumn(
                excel_column=excel_column,
                excel_letter=excel_letter,
                header=normalized_header,
                audit_key=audit_key,
                canonical_field=canonical_field,
                is_unknown=is_unknown,
            )
        )

    unknown_headers = [column.header for column in columns if column.is_unknown]
    if unknown_headers:
        warnings_found.append(
            "Các cột chưa được ánh xạ vẫn được giữ trong dữ liệu audit: "
            + ", ".join(unknown_headers)
            + "."
        )
    return tuple(columns), tuple(warnings_found)


def _parse_rows(
    rows: Sequence[_SourceRow],
    columns: Sequence[DetectedColumn],
    *,
    epoch,
) -> tuple[ParsedInvoiceRow, ...]:  # type: ignore[no-untyped-def]
    parsed_rows: list[ParsedInvoiceRow] = []
    present_fields = frozenset(
        column.canonical_field for column in columns if column.canonical_field is not None
    )

    for row in rows:
        raw_data: dict[str, object] = {}
        canonical_raw: dict[str, object] = {}
        number_formats: dict[str, str | None] = {}
        unknown_data: dict[str, object] = {}
        for column in columns:
            source_cell = row.cells[column.excel_column - 1]
            raw_data[column.audit_key] = source_cell.value
            if column.canonical_field is not None:
                canonical_raw[column.canonical_field] = source_cell.value
                number_formats[column.canonical_field] = source_cell.number_format
            elif column.is_unknown:
                unknown_data[column.audit_key] = source_cell.value

        normalized_data, normalization_issues = normalize_canonical_data(
            canonical_raw,
            number_formats=number_formats,
            epoch=epoch,
        )
        validation = validate_invoice_row(
            normalized_data,
            normalization_issues=normalization_issues,
        )
        parsed_rows.append(
            ParsedInvoiceRow(
                source_row_number=row.row_number,
                raw_data=raw_data,
                normalized_data=normalized_data,
                present_fields=present_fields,
                unknown_data=unknown_data,
                validation=validation,
            )
        )
    return tuple(parsed_rows)


def parse_workbook(
    source: ExcelSource,
    *,
    file_name: str | None = None,
    max_header_rows: int = 50,
) -> WorkbookPreview:
    """Detect and normalize a workbook without making database or filesystem writes."""

    if max_header_rows < 1:
        raise ValueError("max_header_rows must be at least 1")
    prepared_source, resolved_name = _prepare_source(source, file_name)
    workbook = _open_workbook(prepared_source)
    try:
        if not workbook.worksheets:
            raise UnsupportedWorkbookError("Workbook không chứa worksheet nào.")
        candidate = _select_candidate(workbook, max_header_rows)
        worksheet = workbook.worksheets[candidate.index]
        header, source_rows = _snapshot_rows(worksheet, candidate.header_row)
        columns, column_warnings = _build_columns(header, source_rows)
        parsed_rows = _parse_rows(
            source_rows,
            columns,
            epoch=workbook.epoch,
        )

        preview_warnings = list(column_warnings)
        if candidate.state != "visible":
            preview_warnings.append("Sheet hóa đơn được phát hiện đang bị ẩn.")
        if not parsed_rows:
            preview_warnings.append("Workbook không có dòng dữ liệu hóa đơn.")

        return WorkbookPreview(
            file_name=resolved_name,
            sheet_name=candidate.name,
            invoice_type=detect_invoice_type(candidate.rows_before_header),
            header_row=candidate.header_row,
            workbook_epoch=workbook.epoch,
            columns=columns,
            rows=parsed_rows,
            warnings=tuple(preview_warnings),
        )
    finally:
        workbook.close()


read_workbook = parse_workbook
"""Backward-friendly alias for callers that prefer a reader-oriented name."""
