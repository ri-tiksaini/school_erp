"""Rotating file + console logging setup using UTC ISO-8601 timestamps."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import time


class _UTCFormatter(logging.Formatter):
    """Formats log timestamps consistently in UTC ISO-8601."""

    converter = time.gmtime


def setup_logging(logs_dir: Path, level: str = "INFO") -> logging.Logger:
    """Configure root logging to write to data/logs/app.log and stderr."""
    logs_dir.mkdir(parents=True, exist_ok=True)
    log_file = logs_dir / "app.log"

    numeric_level = getattr(logging, level.upper(), logging.INFO)
    formatter = _UTCFormatter(
        fmt="%(asctime)sZ | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    root = logging.getLogger()
    root.setLevel(numeric_level)
    root.handlers.clear()

    file_handler = RotatingFileHandler(
        log_file,
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    root.addHandler(file_handler)
    root.addHandler(stream_handler)

    logger = logging.getLogger("school_erp")
    logger.info("Logging initialized at %s (level=%s)", log_file, level.upper())
    return logger
