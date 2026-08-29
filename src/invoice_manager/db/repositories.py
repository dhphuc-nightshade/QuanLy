"""Commit-free repositories for Phase 1 database access."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from invoice_manager.db.models import (
    Base,
    ImportBatch,
    ImportBatchStatus,
    ImportRow,
    Invoice,
    Supplier,
)

_SQLITE_SAFE_IN_CHUNK = 500


class Repository[ModelT: Base]:
    """Small common repository; callers own commit and rollback boundaries."""

    model: type[ModelT]

    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, entity: ModelT) -> ModelT:
        """Stage one entity without flushing or committing."""
        self.session.add(entity)
        return entity

    def add_all(self, entities: Iterable[ModelT]) -> None:
        """Stage several entities without flushing or committing."""
        self.session.add_all(list(entities))

    def get(self, entity_id: int) -> ModelT | None:
        """Load one entity by primary key."""
        return self.session.get(self.model, entity_id)

    def list(self, *, offset: int = 0, limit: int = 100) -> list[ModelT]:
        """Return a deterministic, bounded page ordered by primary key."""
        if offset < 0:
            msg = "offset must be non-negative."
            raise ValueError(msg)
        if limit <= 0:
            msg = "limit must be positive."
            raise ValueError(msg)
        statement = select(self.model).order_by(self.model.id).offset(offset).limit(limit)
        return list(self.session.scalars(statement))

    def update(self, entity: ModelT, **changes: Any) -> ModelT:
        """Apply mapped column changes without committing them."""
        column_names = {attribute.key for attribute in self.model.__mapper__.column_attrs}
        unknown = sorted(set(changes) - column_names)
        if unknown:
            msg = f"Unknown {self.model.__name__} fields: {', '.join(unknown)}."
            raise ValueError(msg)
        for field_name, value in changes.items():
            setattr(entity, field_name, value)
        return entity

    def delete(self, entity: ModelT) -> None:
        """Stage an entity deletion without committing it."""
        self.session.delete(entity)

    def flush(self) -> None:
        """Flush pending work when generated identifiers are required."""
        self.session.flush()


class InvoiceRepository(Repository[Invoice]):
    """Queries for canonical invoices."""

    model = Invoice

    def get_by_uid(self, invoice_uid: str) -> Invoice | None:
        """Return the invoice with an exact canonical UID."""
        statement = select(Invoice).where(Invoice.invoice_uid == invoice_uid)
        return self.session.scalar(statement)

    def get_by_uids(self, invoice_uids: Iterable[str]) -> dict[str, Invoice]:
        """Load UID matches in chunks below SQLite's common parameter limit."""
        unique_uids = tuple(dict.fromkeys(invoice_uids))
        matches: dict[str, Invoice] = {}
        for start in range(0, len(unique_uids), _SQLITE_SAFE_IN_CHUNK):
            chunk = unique_uids[start : start + _SQLITE_SAFE_IN_CHUNK]
            statement = select(Invoice).where(Invoice.invoice_uid.in_(chunk))
            matches.update(
                {invoice.invoice_uid: invoice for invoice in self.session.scalars(statement)}
            )
        return matches


class SupplierRepository(Repository[Supplier]):
    """Queries for source-derived suppliers."""

    model = Supplier

    def get_by_tax_id(self, tax_id: str) -> Supplier | None:
        """Return a supplier by exact normalized tax identifier."""
        statement = select(Supplier).where(Supplier.tax_id == tax_id)
        return self.session.scalar(statement)


class ImportBatchRepository(Repository[ImportBatch]):
    """Queries for file-level import history."""

    model = ImportBatch

    def find_latest_by_file_hash(
        self,
        file_sha256: str,
        *,
        statuses: Sequence[ImportBatchStatus] = (
            ImportBatchStatus.SUCCESS,
            ImportBatchStatus.PARTIAL,
        ),
    ) -> ImportBatch | None:
        """Find the newest completed import attempt for identical file bytes."""
        if not statuses:
            return None
        statement = (
            select(ImportBatch)
            .where(
                ImportBatch.file_sha256 == file_sha256,
                ImportBatch.status.in_(statuses),
            )
            .order_by(ImportBatch.started_at.desc(), ImportBatch.id.desc())
            .limit(1)
        )
        return self.session.scalar(statement)

    def list_recent(self, *, limit: int = 100) -> list[ImportBatch]:
        """Return recent batches newest first."""
        if limit <= 0:
            msg = "limit must be positive."
            raise ValueError(msg)
        statement = (
            select(ImportBatch)
            .order_by(ImportBatch.started_at.desc(), ImportBatch.id.desc())
            .limit(limit)
        )
        return list(self.session.scalars(statement))


class ImportRowRepository(Repository[ImportRow]):
    """Queries for immutable row-level audit history."""

    model = ImportRow

    def list_for_batch(self, batch_id: int) -> list[ImportRow]:
        """Return audit rows in source order for one batch."""
        statement = (
            select(ImportRow)
            .where(ImportRow.batch_id == batch_id)
            .order_by(ImportRow.source_row_number, ImportRow.id)
        )
        return list(self.session.scalars(statement))

    def list_for_invoice(self, invoice_id: int) -> list[ImportRow]:
        """Return chronological audit history for one invoice."""
        statement = (
            select(ImportRow)
            .where(ImportRow.invoice_id == invoice_id)
            .order_by(ImportRow.created_at, ImportRow.id)
        )
        return list(self.session.scalars(statement))


__all__ = [
    "ImportBatchRepository",
    "ImportRowRepository",
    "InvoiceRepository",
    "Repository",
    "SupplierRepository",
]
