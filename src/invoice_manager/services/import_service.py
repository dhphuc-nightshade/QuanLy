"""Transactional workbook import service.

This module owns the boundary between the read-only Excel parser and the
mutable SQLite database. Repositories deliberately do not commit; the service
creates one auditable batch per uploaded file and records every handled row.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from contextlib import suppress
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from invoice_manager.db.models import (
    ImportBatch,
    ImportBatchStatus,
    ImportRow,
    ImportRowAction,
    Invoice,
    Supplier,
    utc_now,
)
from invoice_manager.db.models import (
    InvoiceType as DbInvoiceType,
)
from invoice_manager.db.repositories import (
    ImportBatchRepository,
    ImportRowRepository,
    InvoiceRepository,
    SupplierRepository,
)
from invoice_manager.importers.excel_reader import ExcelSource, parse_workbook
from invoice_manager.importers.models import (
    CanonicalValue,
    ParsedInvoiceRow,
    ValidationIssue,
    WorkbookPreview,
)
from invoice_manager.importers.models import (
    InvoiceType as ParsedInvoiceType,
)
from invoice_manager.importers.normalizer import AMOUNT_FIELDS

MONEY_QUANT = Decimal("0.0001")
EXCHANGE_RATE_QUANT = Decimal("0.00000001")

INVOICE_FIELDS: tuple[str, ...] = (
    "invoice_type",
    "form_symbol",
    "invoice_symbol",
    "invoice_number",
    "issued_at",
    "seller_tax_id",
    "seller_name",
    "seller_address",
    "buyer_tax_id",
    "buyer_name",
    "buyer_address",
    "buyer_citizen_id",
    "subtotal",
    "tax_amount",
    "discount_amount",
    "fee_amount",
    "total_amount",
    "currency",
    "exchange_rate",
    "invoice_status",
    "check_result",
    "needs_review",
)

COMPARE_FIELDS: tuple[str, ...] = tuple(
    field for field in INVOICE_FIELDS if field not in {"needs_review"}
)


@dataclass(frozen=True, slots=True)
class ImportOptions:
    """Options controlling idempotency of a single uploaded file."""

    force_reimport_same_file: bool = False


@dataclass(frozen=True, slots=True)
class ImportResult:
    """High-level result returned to UI and tests after one import attempt."""

    batch_id: int
    file_name: str
    file_sha256: str
    status: ImportBatchStatus
    total_rows: int
    inserted_rows: int
    updated_rows: int
    unchanged_rows: int
    rejected_rows: int
    skipped_same_file: bool = False
    message: str | None = None


class DuplicateFileImportError(RuntimeError):
    """Raised when the exact same completed file is imported without force."""

    def __init__(self, batch: ImportBatch) -> None:
        super().__init__(
            f"File này đã được import ở batch #{batch.id}; bật force nếu muốn import lại."
        )
        self.batch = batch


def import_workbook(
    source: ExcelSource,
    *,
    session_factory: sessionmaker[Session],
    file_name: str | None = None,
    options: ImportOptions | None = None,
) -> ImportResult:
    """Import one workbook into SQLite with row-level audit history."""

    resolved_options = options or ImportOptions()
    payload, resolved_name = _read_source_bytes(source, file_name)
    file_hash = sha256(payload).hexdigest()

    with session_factory.begin() as session:
        existing_batch = ImportBatchRepository(session).find_latest_by_file_hash(file_hash)
        if existing_batch is not None and not resolved_options.force_reimport_same_file:
            raise DuplicateFileImportError(existing_batch)

    with session_factory.begin() as session:
        batch = ImportBatchRepository(session).add(
            ImportBatch(
                file_name=resolved_name,
                file_sha256=file_hash,
                file_size=len(payload),
                status=ImportBatchStatus.RUNNING,
            )
        )
        session.flush()
        batch_id = batch.id

    try:
        preview = parse_workbook(payload, file_name=resolved_name)
    except Exception as exc:
        return _mark_failed(
            session_factory,
            batch_id=batch_id,
            file_name=resolved_name,
            file_hash=file_hash,
            error_message=str(exc),
        )

    try:
        return _apply_preview(
            session_factory,
            batch_id=batch_id,
            file_name=resolved_name,
            file_hash=file_hash,
            preview=preview,
        )
    except Exception as exc:
        return _mark_failed(
            session_factory,
            batch_id=batch_id,
            file_name=resolved_name,
            file_hash=file_hash,
            error_message=str(exc),
        )


def _read_source_bytes(source: ExcelSource, file_name: str | None) -> tuple[bytes, str]:
    if isinstance(source, (str, Path)):
        path = Path(source)
        return path.read_bytes(), file_name or path.name
    if isinstance(source, (bytes, bytearray)):
        return bytes(source), file_name or "uploaded.xlsx"

    stream = source
    original_position: int | None
    try:
        original_position = stream.tell()
    except (AttributeError, OSError):
        original_position = None
    try:
        with suppress(AttributeError, OSError):
            stream.seek(0)
        payload = stream.read()
    finally:
        if original_position is not None:
            with suppress(AttributeError, OSError):
                stream.seek(original_position)
    if not isinstance(payload, bytes):
        msg = "File tải lên không chứa dữ liệu nhị phân hợp lệ."
        raise TypeError(msg)
    inferred_name = Path(str(getattr(stream, "name", "uploaded.xlsx"))).name
    return payload, file_name or inferred_name


def _apply_preview(
    session_factory: sessionmaker[Session],
    *,
    batch_id: int,
    file_name: str,
    file_hash: str,
    preview: WorkbookPreview,
) -> ImportResult:
    with session_factory.begin() as session:
        batch = session.get(ImportBatch, batch_id)
        if batch is None:
            msg = f"Import batch #{batch_id} không tồn tại."
            raise RuntimeError(msg)

        batch.invoice_type_detected = _to_db_invoice_type(preview.invoice_type)
        batch.total_rows = preview.total_rows

        invoice_repository = InvoiceRepository(session)
        row_repository = ImportRowRepository(session)
        supplier_repository = SupplierRepository(session)
        existing_by_uid = invoice_repository.get_by_uids(
            _candidate_uids(preview.invoice_type, preview.rows)
        )
        seen_in_file: set[str] = set()

        for row in preview.rows:
            if not row.validation.is_valid:
                _add_rejected_row(
                    row_repository,
                    batch,
                    row,
                    _issues_to_message(row.validation.errors),
                )
                batch.rejected_rows += 1
                continue

            uid, needs_review = build_invoice_uid(preview.invoice_type, row.normalized_data)
            if uid in seen_in_file:
                _add_rejected_row(
                    row_repository,
                    batch,
                    row,
                    "Trùng khóa hóa đơn trong cùng file import.",
                    invoice_uid=uid,
                )
                batch.rejected_rows += 1
                continue
            seen_in_file.add(uid)

            invoice_values = _invoice_values(
                preview.invoice_type,
                row.normalized_data,
                needs_review=needs_review or bool(row.validation.warnings),
            )
            invoice = existing_by_uid.get(uid)
            if invoice is None:
                invoice = Invoice(
                    invoice_uid=uid,
                    first_import_batch=batch,
                    last_import_batch=batch,
                    source_first_seen=file_name,
                    source_last_seen=file_name,
                    **invoice_values,
                )
                invoice_repository.add(invoice)
                invoice_repository.flush()
                existing_by_uid[uid] = invoice
                action = ImportRowAction.INSERTED
                changed_json = None
                batch.inserted_rows += 1
            else:
                changed = _changed_fields(invoice, invoice_values, row.present_fields)
                invoice.last_import_batch = batch
                invoice.source_last_seen = file_name
                if changed:
                    for field, change in changed.items():
                        setattr(invoice, field, change["new"])
                    action = ImportRowAction.UPDATED
                    changed_json = _json_dumps(changed)
                    batch.updated_rows += 1
                else:
                    action = ImportRowAction.UNCHANGED
                    changed_json = None
                    batch.unchanged_rows += 1

            _upsert_supplier(supplier_repository, row.normalized_data)
            row_repository.add(
                ImportRow(
                    batch=batch,
                    invoice=invoice,
                    source_row_number=row.source_row_number,
                    invoice_uid=uid,
                    action=action,
                    error_message=_issues_to_message(row.validation.warnings) or None,
                    raw_data_json=_json_dumps(row.raw_data),
                    normalized_data_json=_json_dumps(row.normalized_data),
                    changed_fields_json=changed_json,
                )
            )

        batch.completed_at = utc_now()
        batch.status = (
            ImportBatchStatus.PARTIAL if batch.rejected_rows else ImportBatchStatus.SUCCESS
        )
        return _result_from_batch(batch, file_name=file_name, file_hash=file_hash)


def _candidate_uids(
    invoice_type: ParsedInvoiceType,
    rows: tuple[ParsedInvoiceRow, ...],
) -> tuple[str, ...]:
    uids: list[str] = []
    for row in rows:
        if row.validation.is_valid:
            uid, _needs_review = build_invoice_uid(invoice_type, row.normalized_data)
            uids.append(uid)
    return tuple(uids)


def build_invoice_uid(
    invoice_type: ParsedInvoiceType,
    data: Mapping[str, CanonicalValue],
) -> tuple[str, bool]:
    """Build the exact primary UID or a review-required fallback UID."""

    seller_tax_id = _text_or_empty(data.get("seller_tax_id"))
    form_symbol = _text_or_empty(data.get("form_symbol"))
    invoice_symbol = _text_or_empty(data.get("invoice_symbol"))
    invoice_number = _text_or_empty(data.get("invoice_number"))
    if seller_tax_id and form_symbol and invoice_symbol and invoice_number:
        return (
            _sha256_text("|".join((seller_tax_id, form_symbol, invoice_symbol, invoice_number))),
            False,
        )

    fallback_parts = (
        invoice_type.value,
        seller_tax_id,
        _text_or_empty(data.get("seller_name")),
        invoice_number,
        _json_value(data.get("issued_at")),
        _json_value(_quantize_decimal(data.get("total_amount"), field="total_amount")),
    )
    return _sha256_text("|".join(fallback_parts)), True


def _invoice_values(
    invoice_type: ParsedInvoiceType,
    data: Mapping[str, CanonicalValue],
    *,
    needs_review: bool,
) -> dict[str, object]:
    values: dict[str, object] = {
        "invoice_type": _to_db_invoice_type(invoice_type),
        "needs_review": needs_review,
    }
    for field, value in data.items():
        if field == "issued_at":
            values[field] = _normalize_datetime(value)
        elif field in AMOUNT_FIELDS:
            values[field] = _quantize_decimal(value, field=field)
        else:
            values[field] = value
    return values


def _changed_fields(
    invoice: Invoice,
    incoming: Mapping[str, object],
    present_fields: frozenset[str],
) -> dict[str, dict[str, object]]:
    changed: dict[str, dict[str, object]] = {}
    for field in COMPARE_FIELDS:
        if field != "invoice_type" and field not in present_fields:
            continue
        if field == "needs_review":
            continue
        old_value = _comparable_value(getattr(invoice, field))
        new_value = _comparable_value(incoming[field])
        if old_value != new_value:
            changed[field] = {"old": getattr(invoice, field), "new": incoming[field]}
    if incoming.get("needs_review") and not invoice.needs_review:
        changed["needs_review"] = {"old": invoice.needs_review, "new": True}
    return changed


def _upsert_supplier(
    repository: SupplierRepository,
    data: Mapping[str, CanonicalValue],
) -> None:
    tax_id = data.get("seller_tax_id")
    if not isinstance(tax_id, str) or not tax_id:
        return
    supplier = repository.get_by_tax_id(tax_id)
    name = data.get("seller_name")
    address = data.get("seller_address")
    if supplier is None:
        repository.add(
            Supplier(
                tax_id=tax_id,
                name=name if isinstance(name, str) else None,
                address=address if isinstance(address, str) else None,
            )
        )
        return
    if isinstance(name, str) and name and supplier.name != name:
        supplier.name = name
    if isinstance(address, str) and address and supplier.address != address:
        supplier.address = address


def _add_rejected_row(
    repository: ImportRowRepository,
    batch: ImportBatch,
    row: ParsedInvoiceRow,
    error_message: str,
    *,
    invoice_uid: str | None = None,
) -> None:
    repository.add(
        ImportRow(
            batch=batch,
            source_row_number=row.source_row_number,
            invoice_uid=invoice_uid,
            action=ImportRowAction.REJECTED,
            error_message=error_message,
            raw_data_json=_json_dumps(row.raw_data),
            normalized_data_json=_json_dumps(row.normalized_data),
        )
    )


def _mark_failed(
    session_factory: sessionmaker[Session],
    *,
    batch_id: int,
    file_name: str,
    file_hash: str,
    error_message: str,
) -> ImportResult:
    with session_factory.begin() as session:
        batch = session.get(ImportBatch, batch_id)
        if batch is None:
            return ImportResult(
                batch_id=batch_id,
                file_name=file_name,
                file_sha256=file_hash,
                status=ImportBatchStatus.FAILED,
                total_rows=0,
                inserted_rows=0,
                updated_rows=0,
                unchanged_rows=0,
                rejected_rows=0,
                message=error_message,
            )
        batch.completed_at = utc_now()
        batch.status = ImportBatchStatus.FAILED
        batch.error_message = error_message[:2000]
        return _result_from_batch(
            batch,
            file_name=file_name,
            file_hash=file_hash,
            message=batch.error_message,
        )


def _result_from_batch(
    batch: ImportBatch,
    *,
    file_name: str,
    file_hash: str,
    message: str | None = None,
) -> ImportResult:
    return ImportResult(
        batch_id=batch.id,
        file_name=file_name,
        file_sha256=file_hash,
        status=batch.status,
        total_rows=batch.total_rows,
        inserted_rows=batch.inserted_rows,
        updated_rows=batch.updated_rows,
        unchanged_rows=batch.unchanged_rows,
        rejected_rows=batch.rejected_rows,
        message=message,
    )


def _to_db_invoice_type(invoice_type: ParsedInvoiceType) -> DbInvoiceType:
    return DbInvoiceType(invoice_type.value)


def _sha256_text(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _text_or_empty(value: object) -> str:
    return value if isinstance(value, str) else ""


def _normalize_datetime(value: object) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    return None


def _quantize_decimal(value: object, *, field: str) -> Decimal | None:
    if value is None:
        return None
    if not isinstance(value, Decimal):
        return None
    quant = EXCHANGE_RATE_QUANT if field == "exchange_rate" else MONEY_QUANT
    return value.quantize(quant, rounding=ROUND_HALF_UP)


def _comparable_value(value: object) -> object:
    if isinstance(value, Decimal):
        return value.normalize()
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    return value


def _issues_to_message(issues: tuple[ValidationIssue, ...]) -> str:
    return "; ".join(issue.message for issue in issues)


def _json_dumps(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=_json_value)


def _json_value(value: object) -> object:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.replace(tzinfo=None).isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


__all__ = [
    "DuplicateFileImportError",
    "ImportOptions",
    "ImportResult",
    "build_invoice_uid",
    "import_workbook",
]
