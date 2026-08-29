"""Application settings and runtime path handling."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True, slots=True)
class Settings:
    """Resolved local settings used by the application."""

    project_root: Path
    data_dir: Path
    database_path: Path
    backup_dir: Path
    log_file: Path
    log_level: str
    debug: bool

    @property
    def database_url(self) -> str:
        """Return a SQLAlchemy-compatible SQLite URL."""
        return f"sqlite+pysqlite:///{self.database_path.as_posix()}"

    def ensure_runtime_directories(self) -> None:
        """Create directories required at runtime without creating the database."""
        directories = {
            self.data_dir,
            self.database_path.parent,
            self.backup_dir,
            self.log_file.parent,
        }
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)


def load_settings(project_root: Path | None = None) -> Settings:
    """Load settings from environment variables and the local ``.env`` file."""
    root = (project_root or PROJECT_ROOT).resolve()
    load_dotenv(root / ".env", override=False)

    data_dir = _environment_path("INVOICE_MANAGER_DATA_DIR", root / "data", root)
    database_path = _environment_path(
        "INVOICE_MANAGER_DATABASE_PATH",
        data_dir / "invoices.db",
        root,
    )
    backup_dir = _environment_path(
        "INVOICE_MANAGER_BACKUP_DIR",
        data_dir / "backups",
        root,
    )
    log_file = _environment_path(
        "INVOICE_MANAGER_LOG_FILE",
        root / "logs" / "app.log",
        root,
    )

    return Settings(
        project_root=root,
        data_dir=data_dir,
        database_path=database_path,
        backup_dir=backup_dir,
        log_file=log_file,
        log_level=os.getenv("INVOICE_MANAGER_LOG_LEVEL", "INFO").strip().upper(),
        debug=_environment_bool("INVOICE_MANAGER_DEBUG", default=False),
    )


def _environment_path(name: str, default: Path, root: Path) -> Path:
    raw_value = os.getenv(name)
    path = Path(raw_value).expanduser() if raw_value else default
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def _environment_bool(name: str, *, default: bool) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default

    normalized = raw_value.strip().casefold()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    msg = f"{name} must be a boolean value (true/false)."
    raise ValueError(msg)
