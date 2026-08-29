"""Phase 3 transactional import service tests."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from invoice_manager.db.engine import create_session_factory, create_sqlite_engine
from invoice_manager.db.migrations import run_migrations
from invoice_manager.db.models import (
    ImportBatch,
    ImportBatchStatus,
    ImportRow,
    ImportRowAction,
    Invoice,
    Supplier,
)
from invoice_manager.importers.models import InvoiceType
from invoice_manager.services.import_service import (
    DuplicateFileImportError,
    ImportOptions,
    build_invoice_uid,
    import_workbook,
)
from tests.fixtures.workbook_factory import (
    NORMAL_HEADERS,
    build_workbook,
    normal_row,
    replace_declared_dimension,
)


@pytest.fixture
def session_factory(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    database_url = f"sqlite+pysqlite:///{(tmp_path / 'imports.db').as_posix()}"
    engine = create_sqlite_engine(database_url)
    run_migrations(engine)
    yield create_session_factory(engine)
    engine.dispose()


def test_build_invoice_uid_uses_spec_primary_business_key() -> None:
    data = {
        "seller_tax_id": "0012345678-001",
        "form_symbol": "1",
        "invoice_symbol": "C26TAA",
        "invoice_number": "000123",
        "seller_name": "Ignored",
        "issued_at": datetime(2026, 8, 28),
        "total_amount": Decimal("1358024.0000"),
    }

    uid, needs_review = build_invoice_uid(InvoiceType.NORMAL, data)

    assert uid == sha256(b"0012345678-001|1|C26TAA|000123").hexdigest()
    assert needs_review is False


def test_import_inserts_then_blocks_exact_same_file_by_hash(
    session_factory: sessionmaker[Session],
) -> None:
    workbook = build_workbook(rows=[normal_row()])

    result = import_workbook(workbook, session_factory=session_factory, file_name="first.xlsx")

    assert result.status is ImportBatchStatus.SUCCESS
    assert result.inserted_rows == 1
    assert result.updated_rows == 0
    assert result.unchanged_rows == 0
    assert result.rejected_rows == 0

    with pytest.raises(DuplicateFileImportError):
        import_workbook(workbook, session_factory=session_factory, file_name="first.xlsx")

    forced = import_workbook(
        workbook,
        session_factory=session_factory,
        file_name="first.xlsx",
        options=ImportOptions(force_reimport_same_file=True),
    )
    assert forced.unchanged_rows == 1

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(Invoice)) == 1
        assert session.scalar(select(func.count()).select_from(ImportBatch)) == 2


def test_import_updates_existing_invoice_when_business_key_matches(
    session_factory: sessionmaker[Session],
) -> None:
    first = build_workbook(rows=[normal_row(**{"Tổng tiền thanh toán": 1000})])
    second = build_workbook(rows=[normal_row(**{"Tổng tiền thanh toán": 2000})])

    import_workbook(first, session_factory=session_factory, file_name="original.xlsx")
    result = import_workbook(second, session_factory=session_factory, file_name="edited.xlsx")

    assert result.status is ImportBatchStatus.SUCCESS
    assert result.inserted_rows == 0
    assert result.updated_rows == 1

    with session_factory() as session:
        invoice = session.scalars(select(Invoice)).one()
        assert invoice.total_amount == Decimal("2000.0000")
        assert invoice.source_first_seen == "original.xlsx"
        assert invoice.source_last_seen == "edited.xlsx"
        row = session.scalars(
            select(ImportRow).where(ImportRow.action == ImportRowAction.UPDATED)
        ).one()
        assert '"total_amount"' in (row.changed_fields_json or "")


def test_import_rejects_invalid_and_same_file_duplicate_rows(
    session_factory: sessionmaker[Session],
) -> None:
    workbook = build_workbook(
        rows=[
            normal_row(),
            normal_row(STT=2.0),
            normal_row(STT=3.0, **{"Số hóa đơn": None}),
        ]
    )

    result = import_workbook(workbook, session_factory=session_factory, file_name="dups.xlsx")

    assert result.status is ImportBatchStatus.PARTIAL
    assert result.inserted_rows == 1
    assert result.rejected_rows == 2
    with session_factory() as session:
        rows = session.scalars(select(ImportRow).order_by(ImportRow.source_row_number)).all()
        assert [row.action for row in rows] == [
            ImportRowAction.INSERTED,
            ImportRowAction.REJECTED,
            ImportRowAction.REJECTED,
        ]


def test_import_upserts_supplier_without_overwriting_manual_fields(
    session_factory: sessionmaker[Session],
) -> None:
    workbook = build_workbook(rows=[normal_row()])

    import_workbook(workbook, session_factory=session_factory, file_name="supplier.xlsx")

    with session_factory.begin() as session:
        supplier = session.scalars(select(Supplier)).one()
        supplier.priority = "HIGH"
        supplier.tags = "noi-bo"
        supplier.notes = "giu nguyen"

    changed = build_workbook(rows=[normal_row(**{"Tên người bán/Tên người xuất hàng": "Tên mới"})])
    import_workbook(changed, session_factory=session_factory, file_name="supplier-2.xlsx")

    with session_factory() as session:
        supplier = session.scalars(select(Supplier)).one()
        assert supplier.name == "Tên mới"
        assert supplier.priority == "HIGH"
        assert supplier.tags == "noi-bo"
        assert supplier.notes == "giu nguyen"


def test_tax_channel_bad_dimension_original_shape_imports(
    session_factory: sessionmaker[Session],
) -> None:
    workbook = replace_declared_dimension(
        build_workbook(
            headers=NORMAL_HEADERS,
            rows=[normal_row()],
            styled_blank_rows=2,
        )
    )

    result = import_workbook(workbook, session_factory=session_factory, file_name="tax.xlsx")

    assert result.status is ImportBatchStatus.SUCCESS
    assert result.inserted_rows == 1
