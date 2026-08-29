"""Phase 1 schema, migration, constraint, and relationship tests."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from sqlalchemy import Engine, func, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from invoice_manager.config import Settings
from invoice_manager.db.engine import create_database, create_session_factory, create_sqlite_engine
from invoice_manager.db.migrations import (
    SCHEMA_VERSION,
    get_schema_version,
    run_migrations,
    schema_migrations,
)
from invoice_manager.db.models import (
    ImportBatch,
    ImportBatchStatus,
    ImportRow,
    ImportRowAction,
    Invoice,
    InvoiceType,
)


def _uid(seed: str) -> str:
    return sha256(seed.encode()).hexdigest()


def _database_url(path: Path) -> str:
    return f"sqlite+pysqlite:///{path.as_posix()}"


def _settings(tmp_path: Path) -> Settings:
    data_dir = tmp_path / "data"
    return Settings(
        project_root=tmp_path,
        data_dir=data_dir,
        database_path=data_dir / "invoices.db",
        backup_dir=data_dir / "backups",
        log_file=tmp_path / "logs" / "app.log",
        log_level="INFO",
        debug=False,
    )


@pytest.fixture
def database(tmp_path: Path) -> Iterator[tuple[Engine, sessionmaker[Session]]]:
    engine = create_sqlite_engine(_database_url(tmp_path / "phase1.db"))
    run_migrations(engine)
    yield engine, create_session_factory(engine)
    engine.dispose()


def test_database_auto_creates_and_migration_is_idempotent(tmp_path: Path) -> None:
    settings = _settings(tmp_path)

    first_database = create_database(settings)
    second_database = create_database(settings)
    try:
        assert settings.database_path.is_file()
        assert get_schema_version(first_database.engine) == SCHEMA_VERSION
        assert run_migrations(first_database.engine) == SCHEMA_VERSION

        with first_database.engine.connect() as connection:
            migration_count = connection.scalar(select(func.count()).select_from(schema_migrations))
        assert migration_count == 1
    finally:
        first_database.engine.dispose()
        second_database.engine.dispose()


def test_schema_contains_required_tables_columns_indexes_and_foreign_keys(
    database: tuple[Engine, sessionmaker[Session]],
) -> None:
    engine, _ = database
    schema = inspect(engine)

    assert {"invoices", "suppliers", "import_batches", "import_rows"}.issubset(
        schema.get_table_names()
    )

    invoice_columns = {column["name"]: column for column in schema.get_columns("invoices")}
    assert {
        "invoice_uid",
        "invoice_type",
        "invoice_number",
        "seller_tax_id",
        "buyer_citizen_id",
        "total_amount",
        "first_import_batch_id",
        "last_import_batch_id",
    }.issubset(invoice_columns)
    assert invoice_columns["invoice_uid"]["nullable"] is False
    assert invoice_columns["needs_review"]["nullable"] is False

    invoice_indexes = {index["name"]: index for index in schema.get_indexes("invoices")}
    assert {
        "ux_invoices_invoice_uid",
        "ix_invoices_issued_at",
        "ix_invoices_seller_tax_id",
        "ix_invoices_invoice_number",
        "ix_invoices_invoice_status",
    }.issubset(invoice_indexes)
    assert invoice_indexes["ux_invoices_invoice_uid"]["unique"] == 1

    batch_indexes = {index["name"] for index in schema.get_indexes("import_batches")}
    assert {
        "ix_import_batches_started_at",
        "ix_import_batches_file_sha256_status",
    }.issubset(batch_indexes)
    row_indexes = {index["name"] for index in schema.get_indexes("import_rows")}
    assert {"ix_import_rows_batch_id", "ix_import_rows_invoice_id"}.issubset(row_indexes)

    invoice_foreign_keys = {
        tuple(foreign_key["constrained_columns"]): foreign_key
        for foreign_key in schema.get_foreign_keys("invoices")
    }
    assert invoice_foreign_keys[("first_import_batch_id",)]["referred_table"] == "import_batches"
    assert invoice_foreign_keys[("last_import_batch_id",)]["referred_table"] == "import_batches"

    row_foreign_keys = {
        tuple(foreign_key["constrained_columns"]): foreign_key
        for foreign_key in schema.get_foreign_keys("import_rows")
    }
    assert row_foreign_keys[("batch_id",)]["referred_table"] == "import_batches"
    assert row_foreign_keys[("invoice_id",)]["referred_table"] == "invoices"


def test_sqlite_pragmas_are_enabled(database: tuple[Engine, sessionmaker[Session]]) -> None:
    engine, _ = database
    with engine.connect() as connection:
        foreign_keys = connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one()
        busy_timeout = connection.exec_driver_sql("PRAGMA busy_timeout").scalar_one()
        journal_mode = connection.exec_driver_sql("PRAGMA journal_mode").scalar_one()

    assert foreign_keys == 1
    assert busy_timeout == 5_000
    assert journal_mode.casefold() == "wal"


def test_unique_invoice_uid_is_enforced(
    database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, session_factory = database
    duplicate_uid = _uid("same invoice")

    with session_factory.begin() as session:
        session.add(Invoice(invoice_uid=duplicate_uid, invoice_type=InvoiceType.NORMAL))

    with pytest.raises(IntegrityError), session_factory.begin() as session:
        session.add(Invoice(invoice_uid=duplicate_uid, invoice_type=InvoiceType.POS))

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Invoice)) == 1


def test_identifier_decimal_and_null_values_round_trip_without_corruption(
    database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, session_factory = database
    invoice_uid = _uid("leading-zero-round-trip")

    with session_factory.begin() as session:
        session.add(
            Invoice(
                invoice_uid=invoice_uid,
                invoice_type=InvoiceType.NORMAL,
                invoice_number="000007",
                seller_tax_id="0012345678",
                buyer_citizen_id="000123456789",
                subtotal=None,
                tax_amount=Decimal("1234567.1200"),
                total_amount=Decimal("1234567.1200"),
                exchange_rate=Decimal("1.00000000"),
            )
        )

    with session_factory() as session:
        invoice = session.scalar(select(Invoice).where(Invoice.invoice_uid == invoice_uid))
        assert invoice is not None
        assert invoice.invoice_number == "000007"
        assert invoice.seller_tax_id == "0012345678"
        assert invoice.buyer_citizen_id == "000123456789"
        assert invoice.subtotal is None
        assert invoice.tax_amount == Decimal("1234567.1200")
        assert invoice.total_amount == Decimal("1234567.1200")
        assert invoice.exchange_rate == Decimal("1.00000000")


def test_dual_batch_relationships_and_audit_relationships_are_unambiguous(
    database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, session_factory = database

    with session_factory.begin() as session:
        first_batch = ImportBatch(
            file_name="first.xlsx",
            file_sha256=_uid("first file"),
            file_size=100,
            status=ImportBatchStatus.SUCCESS,
        )
        last_batch = ImportBatch(
            file_name="last.xlsx",
            file_sha256=_uid("last file"),
            file_size=101,
            status=ImportBatchStatus.SUCCESS,
        )
        invoice = Invoice(
            invoice_uid=_uid("relationship invoice"),
            invoice_type=InvoiceType.POS,
            first_import_batch=first_batch,
            last_import_batch=last_batch,
        )
        audit_row = ImportRow(
            batch=last_batch,
            invoice=invoice,
            source_row_number=7,
            invoice_uid=invoice.invoice_uid,
            action=ImportRowAction.INSERTED,
        )
        session.add_all([first_batch, last_batch, invoice, audit_row])
        session.flush()
        invoice_id = invoice.id
        first_batch_id = first_batch.id
        last_batch_id = last_batch.id

    with session_factory() as session:
        invoice = session.get(Invoice, invoice_id)
        first_batch = session.get(ImportBatch, first_batch_id)
        last_batch = session.get(ImportBatch, last_batch_id)
        assert invoice is not None
        assert first_batch is not None
        assert last_batch is not None
        assert invoice.first_import_batch is first_batch
        assert invoice.last_import_batch is last_batch
        assert first_batch.first_seen_invoices == [invoice]
        assert last_batch.last_seen_invoices == [invoice]
        assert invoice.import_rows[0].batch is last_batch
        assert last_batch.rows[0].invoice is invoice


def test_deleting_invoice_keeps_audit_and_foreign_keys_reject_orphans(
    database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, session_factory = database

    with session_factory.begin() as session:
        batch = ImportBatch(
            file_name="audit.xlsx",
            file_sha256=_uid("audit file"),
            file_size=200,
        )
        invoice = Invoice(
            invoice_uid=_uid("audit invoice"),
            invoice_type=InvoiceType.NORMAL,
            first_import_batch=batch,
            last_import_batch=batch,
        )
        row = ImportRow(
            batch=batch,
            invoice=invoice,
            action=ImportRowAction.INSERTED,
            source_row_number=6,
        )
        session.add_all([batch, invoice, row])
        session.flush()
        batch_id = batch.id
        invoice_id = invoice.id
        row_id = row.id

    with session_factory.begin() as session:
        invoice = session.get(Invoice, invoice_id)
        assert invoice is not None
        session.delete(invoice)

    with session_factory() as session:
        row = session.get(ImportRow, row_id)
        assert row is not None
        assert row.invoice_id is None
        assert row.batch_id == batch_id

    with pytest.raises(IntegrityError), session_factory.begin() as session:
        batch = session.get(ImportBatch, batch_id)
        assert batch is not None
        session.delete(batch)

    with pytest.raises(IntegrityError), session_factory.begin() as session:
        session.add(
            ImportRow(
                batch_id=999_999,
                action=ImportRowAction.REJECTED,
                error_message="synthetic validation error",
            )
        )


def test_check_constraints_reject_invalid_uid_and_negative_counters(
    database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, session_factory = database

    with pytest.raises(IntegrityError), session_factory.begin() as session:
        session.add(Invoice(invoice_uid="too-short", invoice_type=InvoiceType.NORMAL))

    with pytest.raises(IntegrityError), session_factory.begin() as session:
        session.add(
            ImportBatch(
                file_name="invalid.xlsx",
                file_sha256=_uid("invalid file"),
                file_size=1,
                rejected_rows=-1,
            )
        )


def test_timestamps_are_created_and_updated(
    database: tuple[Engine, sessionmaker[Session]],
) -> None:
    _, session_factory = database
    invoice_uid = _uid("timestamps")

    with session_factory.begin() as session:
        invoice = Invoice(invoice_uid=invoice_uid, invoice_type=InvoiceType.NORMAL)
        session.add(invoice)
        session.flush()
        created_at = invoice.created_at
        first_updated_at = invoice.updated_at

    with session_factory.begin() as session:
        invoice = session.scalar(select(Invoice).where(Invoice.invoice_uid == invoice_uid))
        assert invoice is not None
        invoice.invoice_status = "VALID"

    with session_factory() as session:
        invoice = session.scalar(select(Invoice).where(Invoice.invoice_uid == invoice_uid))
        assert invoice is not None
        assert isinstance(invoice.created_at, datetime)
        assert invoice.created_at == created_at
        assert invoice.updated_at >= first_updated_at
