"""Tests for Phase 0 application settings."""

from pathlib import Path

import pytest

from invoice_manager.config import load_settings

_SETTING_NAMES = (
    "INVOICE_MANAGER_DATA_DIR",
    "INVOICE_MANAGER_DATABASE_PATH",
    "INVOICE_MANAGER_BACKUP_DIR",
    "INVOICE_MANAGER_LOG_FILE",
    "INVOICE_MANAGER_LOG_LEVEL",
    "INVOICE_MANAGER_DEBUG",
)


@pytest.fixture(autouse=True)
def clear_settings_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep developer machine settings from leaking into deterministic tests."""
    for name in _SETTING_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_default_paths_are_local_to_project(tmp_path: Path) -> None:
    settings = load_settings(tmp_path)

    assert settings.data_dir == tmp_path / "data"
    assert settings.database_path == tmp_path / "data" / "invoices.db"
    assert settings.backup_dir == tmp_path / "data" / "backups"
    assert settings.log_file == tmp_path / "logs" / "app.log"
    assert settings.database_url.endswith("/data/invoices.db")
    assert settings.debug is False


def test_relative_environment_paths_resolve_from_project(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("INVOICE_MANAGER_DATA_DIR", "runtime/data")
    monkeypatch.setenv("INVOICE_MANAGER_DATABASE_PATH", "runtime/custom.db")
    monkeypatch.setenv("INVOICE_MANAGER_BACKUP_DIR", "runtime/backups")
    monkeypatch.setenv("INVOICE_MANAGER_LOG_FILE", "runtime/logs/test.log")
    monkeypatch.setenv("INVOICE_MANAGER_LOG_LEVEL", "debug")
    monkeypatch.setenv("INVOICE_MANAGER_DEBUG", "yes")

    settings = load_settings(tmp_path)
    settings.ensure_runtime_directories()

    assert settings.data_dir == tmp_path / "runtime" / "data"
    assert settings.database_path == tmp_path / "runtime" / "custom.db"
    assert settings.backup_dir.is_dir()
    assert settings.log_file.parent.is_dir()
    assert settings.log_level == "DEBUG"
    assert settings.debug is True
    assert not settings.database_path.exists()


def test_invalid_debug_value_is_rejected(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("INVOICE_MANAGER_DEBUG", "sometimes")

    with pytest.raises(ValueError, match="INVOICE_MANAGER_DEBUG"):
        load_settings(tmp_path)
