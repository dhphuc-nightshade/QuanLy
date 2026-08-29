"""Typed SQLAlchemy models for the local invoice database."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utc_now() -> datetime:
    """Return a naive UTC timestamp, the database-wide timestamp convention."""
    return datetime.now(UTC).replace(tzinfo=None)


class Base(DeclarativeBase):
    """Declarative base shared by all application tables."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class InvoiceType(StrEnum):
    """Supported canonical invoice formats."""

    NORMAL = "NORMAL"
    POS = "POS"


class SupplierStatus(StrEnum):
    """Manual supplier lifecycle state."""

    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    WATCH = "WATCH"


class ImportBatchStatus(StrEnum):
    """Lifecycle state for one uploaded file."""

    RUNNING = "RUNNING"
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class ImportRowAction(StrEnum):
    """Audit outcome for one source row."""

    INSERTED = "INSERTED"
    UPDATED = "UPDATED"
    UNCHANGED = "UNCHANGED"
    REJECTED = "REJECTED"


INVOICE_TYPE_DB_ENUM = Enum(
    InvoiceType,
    name="invoice_type",
    native_enum=False,
    create_constraint=True,
    validate_strings=True,
    values_callable=lambda members: [member.value for member in members],
)
SUPPLIER_STATUS_DB_ENUM = Enum(
    SupplierStatus,
    name="supplier_status",
    native_enum=False,
    create_constraint=True,
    validate_strings=True,
    values_callable=lambda members: [member.value for member in members],
)
IMPORT_BATCH_STATUS_DB_ENUM = Enum(
    ImportBatchStatus,
    name="import_batch_status",
    native_enum=False,
    create_constraint=True,
    validate_strings=True,
    values_callable=lambda members: [member.value for member in members],
)
IMPORT_ROW_ACTION_DB_ENUM = Enum(
    ImportRowAction,
    name="import_row_action",
    native_enum=False,
    create_constraint=True,
    validate_strings=True,
    values_callable=lambda members: [member.value for member in members],
)


class TimestampMixin:
    """Creation/update timestamps shared by mutable records."""

    created_at: Mapped[datetime] = mapped_column(DateTime(), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(),
        default=utc_now,
        onupdate=utc_now,
        nullable=False,
    )


class ImportBatch(Base):
    """One traceable attempt to import one workbook."""

    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint("file_size >= 0", name="file_size_nonnegative"),
        CheckConstraint("total_rows >= 0", name="total_rows_nonnegative"),
        CheckConstraint("inserted_rows >= 0", name="inserted_rows_nonnegative"),
        CheckConstraint("updated_rows >= 0", name="updated_rows_nonnegative"),
        CheckConstraint("unchanged_rows >= 0", name="unchanged_rows_nonnegative"),
        CheckConstraint("rejected_rows >= 0", name="rejected_rows_nonnegative"),
        Index("ix_import_batches_started_at", "started_at"),
        Index("ix_import_batches_file_sha256_status", "file_sha256", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    file_name: Mapped[str] = mapped_column(String(512), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)

    invoice_type_detected: Mapped[InvoiceType | None] = mapped_column(
        INVOICE_TYPE_DB_ENUM,
        nullable=True,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(), default=utc_now, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(), nullable=True)

    total_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
    inserted_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
    updated_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
    unchanged_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )
    rejected_rows: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default=text("0"),
        nullable=False,
    )

    status: Mapped[ImportBatchStatus] = mapped_column(
        IMPORT_BATCH_STATUS_DB_ENUM,
        default=ImportBatchStatus.RUNNING,
        server_default=text("'RUNNING'"),
        nullable=False,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    rows: Mapped[list[ImportRow]] = relationship(
        back_populates="batch",
        order_by="ImportRow.id",
        passive_deletes="all",
    )
    first_seen_invoices: Mapped[list[Invoice]] = relationship(
        back_populates="first_import_batch",
        foreign_keys="Invoice.first_import_batch_id",
        passive_deletes="all",
    )
    last_seen_invoices: Mapped[list[Invoice]] = relationship(
        back_populates="last_import_batch",
        foreign_keys="Invoice.last_import_batch_id",
        passive_deletes="all",
    )


class Invoice(TimestampMixin, Base):
    """Canonical invoice record kept idempotent by ``invoice_uid``."""

    __tablename__ = "invoices"
    __table_args__ = (
        CheckConstraint("length(invoice_uid) = 64", name="invoice_uid_sha256_length"),
        CheckConstraint("needs_review IN (0, 1)", name="needs_review_boolean"),
        Index("ux_invoices_invoice_uid", "invoice_uid", unique=True),
        Index("ix_invoices_issued_at", "issued_at"),
        Index("ix_invoices_seller_tax_id", "seller_tax_id"),
        Index("ix_invoices_invoice_number", "invoice_number"),
        Index("ix_invoices_invoice_status", "invoice_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    invoice_uid: Mapped[str] = mapped_column(String(64), nullable=False)
    invoice_type: Mapped[InvoiceType] = mapped_column(INVOICE_TYPE_DB_ENUM, nullable=False)

    form_symbol: Mapped[str | None] = mapped_column(String(128), nullable=True)
    invoice_symbol: Mapped[str | None] = mapped_column(String(128), nullable=True)
    invoice_number: Mapped[str | None] = mapped_column(String(128), nullable=True)
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(), nullable=True)

    seller_tax_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    seller_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    seller_address: Mapped[str | None] = mapped_column(Text, nullable=True)

    buyer_tax_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    buyer_name: Mapped[str | None] = mapped_column(Text, nullable=True)
    buyer_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    buyer_citizen_id: Mapped[str | None] = mapped_column(String(64), nullable=True)

    subtotal: Mapped[Decimal | None] = mapped_column(Numeric(24, 4), nullable=True)
    tax_amount: Mapped[Decimal | None] = mapped_column(Numeric(24, 4), nullable=True)
    discount_amount: Mapped[Decimal | None] = mapped_column(Numeric(24, 4), nullable=True)
    fee_amount: Mapped[Decimal | None] = mapped_column(Numeric(24, 4), nullable=True)
    total_amount: Mapped[Decimal | None] = mapped_column(Numeric(24, 4), nullable=True)

    currency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    exchange_rate: Mapped[Decimal | None] = mapped_column(Numeric(24, 8), nullable=True)

    invoice_status: Mapped[str | None] = mapped_column(Text, nullable=True)
    check_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    needs_review: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("0"),
        nullable=False,
    )

    source_first_seen: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source_last_seen: Mapped[str | None] = mapped_column(String(512), nullable=True)
    first_import_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="RESTRICT"),
        nullable=True,
    )
    last_import_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="RESTRICT"),
        nullable=True,
    )

    first_import_batch: Mapped[ImportBatch | None] = relationship(
        back_populates="first_seen_invoices",
        foreign_keys=[first_import_batch_id],
    )
    last_import_batch: Mapped[ImportBatch | None] = relationship(
        back_populates="last_seen_invoices",
        foreign_keys=[last_import_batch_id],
    )
    import_rows: Mapped[list[ImportRow]] = relationship(
        back_populates="invoice",
        order_by="ImportRow.id",
        passive_deletes=True,
    )


class Supplier(TimestampMixin, Base):
    """Source-derived supplier plus user-maintained management metadata."""

    __tablename__ = "suppliers"
    __table_args__ = (Index("ux_suppliers_tax_id", "tax_id", unique=True),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tax_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    name: Mapped[str | None] = mapped_column(Text, nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[SupplierStatus] = mapped_column(
        SUPPLIER_STATUS_DB_ENUM,
        default=SupplierStatus.ACTIVE,
        server_default=text("'ACTIVE'"),
        nullable=False,
    )
    priority: Mapped[str | None] = mapped_column(String(64), nullable=True)
    tags: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ImportRow(Base):
    """Immutable audit record for one row handled by an import batch."""

    __tablename__ = "import_rows"
    __table_args__ = (
        CheckConstraint(
            "source_row_number IS NULL OR source_row_number > 0",
            name="source_row_number_positive",
        ),
        Index("ix_import_rows_batch_id", "batch_id"),
        Index("ix_import_rows_invoice_id", "invoice_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("import_batches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_row_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    invoice_id: Mapped[int | None] = mapped_column(
        ForeignKey("invoices.id", ondelete="SET NULL"),
        nullable=True,
    )
    invoice_uid: Mapped[str | None] = mapped_column(String(64), nullable=True)

    action: Mapped[ImportRowAction] = mapped_column(IMPORT_ROW_ACTION_DB_ENUM, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_data_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_data_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    changed_fields_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(), default=utc_now, nullable=False)

    batch: Mapped[ImportBatch] = relationship(back_populates="rows")
    invoice: Mapped[Invoice | None] = relationship(back_populates="import_rows")


__all__ = [
    "Base",
    "ImportBatch",
    "ImportBatchStatus",
    "ImportRow",
    "ImportRowAction",
    "Invoice",
    "InvoiceType",
    "Supplier",
    "SupplierStatus",
    "utc_now",
]
