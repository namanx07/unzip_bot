"""
Structured logging — console + rotating file handlers.
Separate log files: bot.log, cleanup.log, error.log
"""

import logging
import sys
from logging.handlers import RotatingFileHandler

from config.settings import settings


def setup_logger(name: str = "extractbot") -> logging.Logger:
    """Create and configure the root application logger."""
    logger = logging.getLogger(name)

    if logger.handlers:
        return logger

    logger.setLevel(getattr(logging, settings.LOG_LEVEL.upper(), logging.DEBUG))

    log_dir = settings.LOG_DIR
    log_dir.mkdir(parents=True, exist_ok=True)

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # ── Console (INFO+) ───────────────────────────────────
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)
    logger.addHandler(console)

    # ── bot.log (all levels) ──────────────────────────────
    bot_handler = RotatingFileHandler(
        log_dir / "bot.log",
        maxBytes=settings.LOG_MAX_BYTES,
        backupCount=settings.LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    bot_handler.setLevel(logging.DEBUG)
    bot_handler.setFormatter(fmt)
    logger.addHandler(bot_handler)

    # ── error.log (ERROR+ only) ───────────────────────────
    err_handler = RotatingFileHandler(
        log_dir / "error.log",
        maxBytes=settings.LOG_MAX_BYTES,
        backupCount=3,
        encoding="utf-8",
    )
    err_handler.setLevel(logging.ERROR)
    err_handler.setFormatter(fmt)
    logger.addHandler(err_handler)

    return logger


def setup_cleanup_logger() -> logging.Logger:
    """Separate logger for cleanup operations → cleanup.log."""
    logger = logging.getLogger("extractbot.cleanup")

    if logger.handlers:
        return logger

    log_dir = settings.LOG_DIR
    log_dir.mkdir(parents=True, exist_ok=True)

    fmt = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    handler = RotatingFileHandler(
        log_dir / "cleanup.log",
        maxBytes=settings.LOG_MAX_BYTES,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setLevel(logging.DEBUG)
    handler.setFormatter(fmt)
    logger.addHandler(handler)

    return logger


def get_logger(module: str) -> logging.Logger:
    """Get a child logger for a specific module."""
    return logging.getLogger(f"extractbot.{module}")


class JobLogAdapter(logging.LoggerAdapter):
    """Adapter that prefixes every message with [job:<id>]."""

    def process(self, msg, kwargs):
        return f"[job:{self.extra['job_id']}] {msg}", kwargs
