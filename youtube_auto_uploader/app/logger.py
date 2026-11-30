"""Rotating file + in-memory log bridge for the UI."""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Callable, Optional

from .paths import log_dir


LogCallback = Callable[[str, str], None]  # level, message


class UiLogHandler(logging.Handler):
    def __init__(self, callback: Optional[LogCallback] = None) -> None:
        super().__init__()
        self.callback = callback

    def emit(self, record: logging.LogRecord) -> None:
        if not self.callback:
            return
        try:
            msg = self.format(record)
            self.callback(record.levelname, msg)
        except Exception:
            self.handleError(record)


def setup_logging(ui_callback: Optional[LogCallback] = None) -> logging.Logger:
    logger = logging.getLogger("youtube_auto_uploader")
    logger.setLevel(logging.DEBUG)
    logger.handlers.clear()

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    log_path: Path = log_dir() / "app.log"
    file_handler = RotatingFileHandler(
        log_path, maxBytes=5_000_000, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)
    logger.addHandler(file_handler)

    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(fmt)
    logger.addHandler(console)

    if ui_callback:
        ui_handler = UiLogHandler(ui_callback)
        ui_handler.setLevel(logging.INFO)
        ui_handler.setFormatter(fmt)
        logger.addHandler(ui_handler)

    return logger


def get_logger() -> logging.Logger:
    return logging.getLogger("youtube_auto_uploader")
