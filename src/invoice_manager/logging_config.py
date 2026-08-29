"""Central logging setup for the local application."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from invoice_manager.config import Settings

LOGGER_NAME = "invoice_manager"
_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"


def configure_logging(settings: Settings) -> logging.Logger:
    """Configure console and rotating-file handlers without duplicating them."""
    settings.ensure_runtime_directories()
    level = _parse_log_level(settings.log_level)
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    logger.propagate = False
    formatter = logging.Formatter(_FORMAT)

    if not _has_console_handler(logger):
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        console_handler.setLevel(level)
        logger.addHandler(console_handler)

    resolved_log_file = settings.log_file.resolve()
    if not _has_file_handler(logger, resolved_log_file):
        file_handler = RotatingFileHandler(
            resolved_log_file,
            maxBytes=2 * 1024 * 1024,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.setLevel(level)
        logger.addHandler(file_handler)

    return logger


def _parse_log_level(value: str) -> int:
    level = getattr(logging, value.upper(), None)
    if not isinstance(level, int):
        msg = f"Unsupported log level: {value!r}"
        raise ValueError(msg)
    return level


def _has_console_handler(logger: logging.Logger) -> bool:
    return any(type(handler) is logging.StreamHandler for handler in logger.handlers)


def _has_file_handler(logger: logging.Logger, log_file: Path) -> bool:
    return any(
        isinstance(handler, RotatingFileHandler)
        and Path(handler.baseFilename).resolve() == log_file
        for handler in logger.handlers
    )
