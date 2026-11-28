"""Structured logging configuration without global state mutation side effects."""

import logging
from pathlib import Path
from typing import TextIO


def setup_logging(
    level: str = "INFO",
    log_file: Path | None = None,
    stream: TextIO | None = None,
) -> logging.Logger:
    """Configure and return the application root logger."""
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger = logging.getLogger("dhaka_ers")
    logger.setLevel(numeric_level)
    logger.propagate = False

    # Clear existing handlers when explicitly reconfigured to avoid duplicate log lines
    logger.handlers.clear()

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler(stream)
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setLevel(numeric_level)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def get_logger(module_name: str) -> logging.Logger:
    """Return a namespaced child logger for a specific module."""
    return logging.getLogger(f"dhaka_ers.{module_name}")
