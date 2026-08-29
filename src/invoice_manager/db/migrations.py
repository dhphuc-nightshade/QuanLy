"""Small, versioned schema migrations suitable for the SQLite MVP."""

from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import (
    Column,
    Connection,
    DateTime,
    Engine,
    Integer,
    MetaData,
    Table,
    inspect,
    select,
)

from invoice_manager.db.models import Base, utc_now

SCHEMA_VERSION = 1

_migration_metadata = MetaData()
schema_migrations = Table(
    "schema_migrations",
    _migration_metadata,
    Column("version", Integer, primary_key=True),
    Column("applied_at", DateTime(), nullable=False),
)


class MigrationError(RuntimeError):
    """Raised when the on-disk schema cannot be migrated safely."""


def _create_initial_schema(connection: Connection) -> None:
    """Migration 1: create the four Phase 1 business/audit tables."""
    Base.metadata.create_all(bind=connection)


MIGRATIONS: tuple[tuple[int, Callable[[Connection], None]], ...] = ((1, _create_initial_schema),)


def run_migrations(engine: Engine) -> int:
    """Apply every missing migration atomically and return the schema version."""
    with engine.begin() as connection:
        schema_migrations.create(bind=connection, checkfirst=True)
        applied_versions = set(
            connection.execute(select(schema_migrations.c.version)).scalars().all()
        )

        unsupported = sorted(version for version in applied_versions if version > SCHEMA_VERSION)
        if unsupported:
            msg = (
                "Database schema is newer than this application "
                f"(found version {unsupported[-1]}, supported {SCHEMA_VERSION})."
            )
            raise MigrationError(msg)

        for version, migration in MIGRATIONS:
            if version in applied_versions:
                continue
            migration(connection)
            connection.execute(
                schema_migrations.insert().values(version=version, applied_at=utc_now())
            )

    return get_schema_version(engine)


def get_schema_version(engine: Engine) -> int:
    """Return the highest applied version, or zero for an uninitialized database."""
    if not inspect(engine).has_table(schema_migrations.name):
        return 0
    with engine.connect() as connection:
        versions = connection.execute(select(schema_migrations.c.version)).scalars().all()
    return max(versions, default=0)


__all__ = [
    "MIGRATIONS",
    "SCHEMA_VERSION",
    "MigrationError",
    "get_schema_version",
    "run_migrations",
    "schema_migrations",
]
