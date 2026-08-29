"""Public database foundation for the invoice manager."""

from invoice_manager.db.engine import (
    Database,
    create_database,
    create_session_factory,
    create_sqlite_engine,
    get_database,
)
from invoice_manager.db.migrations import SCHEMA_VERSION, get_schema_version, run_migrations
from invoice_manager.db.models import (
    Base,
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

__all__ = [
    "SCHEMA_VERSION",
    "Base",
    "Database",
    "ImportBatch",
    "ImportBatchRepository",
    "ImportBatchStatus",
    "ImportRow",
    "ImportRowAction",
    "ImportRowRepository",
    "Invoice",
    "InvoiceRepository",
    "InvoiceType",
    "Supplier",
    "SupplierRepository",
    "SupplierStatus",
    "create_database",
    "create_session_factory",
    "create_sqlite_engine",
    "get_database",
    "get_schema_version",
    "run_migrations",
]
