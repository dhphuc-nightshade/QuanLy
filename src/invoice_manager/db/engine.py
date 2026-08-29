"""SQLite engine and SQLAlchemy session construction."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from invoice_manager.config import Settings, load_settings

SQLITE_BUSY_TIMEOUT_MS = 5_000


@dataclass(frozen=True, slots=True)
class Database:
    """Engine and session factory initialized against one schema."""

    engine: Engine
    session_factory: sessionmaker[Session]


def create_sqlite_engine(
    database_url: str,
    *,
    echo: bool = False,
    busy_timeout_ms: int = SQLITE_BUSY_TIMEOUT_MS,
) -> Engine:
    """Create a SQLite engine with safe local-application pragmas."""
    url = make_url(database_url)
    if not url.drivername.startswith("sqlite"):
        msg = f"Only SQLite database URLs are supported, got {url.drivername!r}."
        raise ValueError(msg)
    if busy_timeout_ms < 0:
        msg = "busy_timeout_ms must be non-negative."
        raise ValueError(msg)

    engine_options: dict[str, Any] = {
        "connect_args": {"check_same_thread": False},
        "echo": echo,
        "future": True,
        "pool_pre_ping": True,
    }
    is_memory_database = url.database in {None, "", ":memory:"}
    if is_memory_database:
        engine_options["poolclass"] = StaticPool

    engine = create_engine(database_url, **engine_options)

    @event.listens_for(engine, "connect")
    def configure_sqlite_connection(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute(f"PRAGMA busy_timeout={busy_timeout_ms:d}")
            if not is_memory_database:
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.fetchone()
            cursor.execute("PRAGMA synchronous=NORMAL")
        finally:
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Build sessions whose transaction lifecycle is controlled by services."""
    return sessionmaker(
        bind=engine,
        class_=Session,
        autoflush=False,
        expire_on_commit=False,
    )


def create_database(settings: Settings) -> Database:
    """Create runtime directories, migrate the schema, and return DB handles."""
    from invoice_manager.db.migrations import run_migrations

    settings.ensure_runtime_directories()
    engine = create_sqlite_engine(settings.database_url)
    try:
        run_migrations(engine)
    except BaseException:
        engine.dispose()
        raise
    return Database(engine=engine, session_factory=create_session_factory(engine))


@lru_cache(maxsize=8)
def _cached_database(database_url: str) -> Database:
    """Initialize one shared engine per resolved application database URL."""
    from invoice_manager.db.migrations import run_migrations

    engine = create_sqlite_engine(database_url)
    try:
        run_migrations(engine)
    except BaseException:
        engine.dispose()
        raise
    return Database(engine=engine, session_factory=create_session_factory(engine))


def get_database(settings: Settings | None = None) -> Database:
    """Return the initialized application database, creating it on first use."""
    resolved_settings = settings or load_settings()
    resolved_settings.ensure_runtime_directories()
    return _cached_database(resolved_settings.database_url)


def clear_database_cache() -> None:
    """Clear cached handles; intended for deterministic tests and shutdown hooks."""
    _cached_database.cache_clear()


__all__ = [
    "SQLITE_BUSY_TIMEOUT_MS",
    "Database",
    "clear_database_cache",
    "create_database",
    "create_session_factory",
    "create_sqlite_engine",
    "get_database",
]
