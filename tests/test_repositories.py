"""Phase 1 repository and transaction-boundary tests."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from invoice_manager.db.engine import create_session_factory, create_sqlite_engine
from invoice_manager.db.migrations import run_migrations
from invoice_manager.db.models import (
    ImportBatch,
    ImportBatchStatus,
    ImportRow,
    ImportRowAction,
    Invoice,
    InvoiceType,
    Supplier,
    SupplierStatus,
)
from invoice_manager.db.repositories import (
    ImportBatchRepository,
    ImportRowRepository,
    InvoiceRepository,
    SupplierRepository,
)


def _uid(seed: str) -> str:
    return sha256(seed.encode()).hexdigest()


@pytest.fixture
def session_factory(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'repositories.db').as_posix()}"
    engine = create_sqlite_engine(database_url)
    run_migrations(engine)
    yield create_session_factory(engine)
    engine.dispose()


def test_invoice_repository_supports_crud_without_owning_transactions(
    session_factory: sessionmaker[Session],
) -> None:
    invoice_uid = _uid("repository-crud")

    with session_factory.begin() as session:
        repository = InvoiceRepository(session)
        invoice = repository.add(
            Invoice(
                invoice_uid=invoice_uid,
                invoice_type=InvoiceType.NORMAL,
                invoice_number="000001",
            )
        )
        repository.flush()
        invoice_id = invoice.id

    with session_factory.begin() as session:
        repository = InvoiceRepository(session)
        invoice = repository.get(invoice_id)
        assert invoice is not None
        assert repository.get_by_uid(invoice_uid) is invoice
        repository.update(invoice, invoice_status="APPROVED", source_last_seen="second.xlsx")

    with session_factory() as session:
        repository = InvoiceRepository(session)
        invoice = repository.get(invoice_id)
        assert invoice is not None
        assert invoice.invoice_status == "APPROVED"
        assert repository.list() == [invoice]

        repository.delete(invoice)
        session.rollback()

    with session_factory() as session:
        assert InvoiceRepository(session).get(invoice_id) is not None

    with session_factory.begin() as session:
        repository = InvoiceRepository(session)
        invoice = repository.get(invoice_id)
        assert invoice is not None
        repository.delete(invoice)

    with session_factory() as session:
        assert InvoiceRepository(session).get(invoice_id) is None


def test_repository_flush_then_caller_rollback_leaves_no_record(
    session_factory: sessionmaker[Session],
) -> None:
    session = session_factory()
    try:
        repository = InvoiceRepository(session)
        invoice = repository.add(
            Invoice(invoice_uid=_uid("must-roll-back"), invoice_type=InvoiceType.POS)
        )
        repository.flush()
        assert invoice.id is not None
        session.rollback()
    finally:
        session.close()

    with session_factory() as verification_session:
        count = verification_session.scalar(select(func.count()).select_from(Invoice))
        assert count == 0


def test_transaction_exception_rolls_back_insert_and_existing_update(
    session_factory: sessionmaker[Session],
) -> None:
    original_uid = _uid("existing")
    inserted_uid = _uid("new")

    with session_factory.begin() as session:
        session.add(
            Invoice(
                invoice_uid=original_uid,
                invoice_type=InvoiceType.NORMAL,
                invoice_status="ORIGINAL",
            )
        )

    with (
        pytest.raises(RuntimeError, match="synthetic transaction failure"),
        session_factory.begin() as session,
    ):
        repository = InvoiceRepository(session)
        existing = repository.get_by_uid(original_uid)
        assert existing is not None
        repository.update(existing, invoice_status="SHOULD_ROLL_BACK")
        repository.add(Invoice(invoice_uid=inserted_uid, invoice_type=InvoiceType.NORMAL))
        repository.flush()
        raise RuntimeError("synthetic transaction failure")

    with session_factory() as session:
        repository = InvoiceRepository(session)
        existing = repository.get_by_uid(original_uid)
        assert existing is not None
        assert existing.invoice_status == "ORIGINAL"
        assert repository.get_by_uid(inserted_uid) is None


def test_invoice_repository_bulk_uid_lookup_is_chunked_and_exact(
    session_factory: sessionmaker[Session],
) -> None:
    invoices = [
        Invoice(
            invoice_uid=_uid(f"bulk-{index}"),
            invoice_type=InvoiceType.NORMAL,
            invoice_number=f"{index:06d}",
        )
        for index in range(505)
    ]
    with session_factory.begin() as session:
        InvoiceRepository(session).add_all(invoices)

    requested_uids = [invoice.invoice_uid for invoice in invoices]
    requested_uids.extend([requested_uids[0], _uid("not present")])
    with session_factory() as session:
        matches = InvoiceRepository(session).get_by_uids(requested_uids)

    assert len(matches) == 505
    assert set(matches) == {invoice.invoice_uid for invoice in invoices}


def test_supplier_repository_preserves_nullable_tax_ids_and_manual_fields(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        repository = SupplierRepository(session)
        supplier = repository.add(
            Supplier(
                tax_id="0012345678",
                name="Nhà cung cấp tổng hợp",
                status=SupplierStatus.WATCH,
                priority="HIGH",
                tags="quan-trong",
                notes="ghi chú nội bộ",
            )
        )
        repository.add(Supplier(tax_id=None, name="Thiếu MST A"))
        repository.add(Supplier(tax_id=None, name="Thiếu MST B"))
        repository.flush()
        supplier_id = supplier.id

    with session_factory.begin() as session:
        repository = SupplierRepository(session)
        supplier = repository.get_by_tax_id("0012345678")
        assert supplier is not None
        assert supplier.id == supplier_id
        repository.update(supplier, name="Tên nguồn mới", address="Địa chỉ mới")

    with session_factory() as session:
        supplier = SupplierRepository(session).get(supplier_id)
        assert supplier is not None
        assert supplier.name == "Tên nguồn mới"
        assert supplier.status is SupplierStatus.WATCH
        assert supplier.priority == "HIGH"
        assert supplier.tags == "quan-trong"
        assert supplier.notes == "ghi chú nội bộ"
        assert len(SupplierRepository(session).list()) == 3


def test_supplier_tax_id_unique_constraint_allows_multiple_nulls(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        session.add(Supplier(tax_id="0101010101", name="First"))

    with pytest.raises(IntegrityError), session_factory.begin() as session:
        session.add(Supplier(tax_id="0101010101", name="Duplicate"))

    with session_factory.begin() as session:
        session.add_all(
            [
                Supplier(tax_id=None, name="Unknown one"),
                Supplier(tax_id=None, name="Unknown two"),
            ]
        )


def test_batch_and_audit_repositories_return_deterministic_history(
    session_factory: sessionmaker[Session],
) -> None:
    file_hash = _uid("same file")
    start = datetime(2026, 1, 1, 8, 0)

    with session_factory.begin() as session:
        failed = ImportBatch(
            file_name="failed.xlsx",
            file_sha256=file_hash,
            file_size=10,
            started_at=start + timedelta(hours=3),
            status=ImportBatchStatus.FAILED,
        )
        success = ImportBatch(
            file_name="success.xlsx",
            file_sha256=file_hash,
            file_size=10,
            started_at=start,
            status=ImportBatchStatus.SUCCESS,
        )
        partial = ImportBatch(
            file_name="partial.xlsx",
            file_sha256=file_hash,
            file_size=10,
            started_at=start + timedelta(hours=2),
            status=ImportBatchStatus.PARTIAL,
        )
        invoice = Invoice(
            invoice_uid=_uid("history invoice"),
            invoice_type=InvoiceType.NORMAL,
            first_import_batch=success,
            last_import_batch=partial,
        )
        rows = [
            ImportRow(
                batch=partial,
                invoice=invoice,
                source_row_number=row_number,
                action=ImportRowAction.UNCHANGED,
            )
            for row_number in (8, 6, 7)
        ]
        session.add_all([failed, success, partial, invoice, *rows])
        session.flush()
        partial_id = partial.id
        invoice_id = invoice.id

    with session_factory() as session:
        batch_repository = ImportBatchRepository(session)
        latest = batch_repository.find_latest_by_file_hash(file_hash)
        assert latest is not None
        assert latest.status is ImportBatchStatus.PARTIAL
        assert batch_repository.list_recent(limit=2)[0].status is ImportBatchStatus.FAILED

        row_repository = ImportRowRepository(session)
        assert [row.source_row_number for row in row_repository.list_for_batch(partial_id)] == [
            6,
            7,
            8,
        ]
        assert len(row_repository.list_for_invoice(invoice_id)) == 3


def test_repository_rejects_unknown_updates_and_invalid_pages(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as session:
        repository = InvoiceRepository(session)
        invoice = Invoice(invoice_uid=_uid("validation"), invoice_type=InvoiceType.NORMAL)

        with pytest.raises(ValueError, match="Unknown Invoice fields"):
            repository.update(invoice, does_not_exist="value")
        with pytest.raises(ValueError, match="offset"):
            repository.list(offset=-1)
        with pytest.raises(ValueError, match="limit"):
            repository.list(limit=0)
        with pytest.raises(ValueError, match="limit"):
            ImportBatchRepository(session).list_recent(limit=0)


def test_session_factory_does_not_expire_committed_entities(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        invoice = Invoice(
            invoice_uid=_uid("not-expired"),
            invoice_type=InvoiceType.NORMAL,
            invoice_number="000099",
        )
        session.add(invoice)

    assert invoice.invoice_number == "000099"
