"""Process-wide paths, settings, database, and log."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from youtube_uploader.database import Database
from youtube_uploader.logging_setup import LOGGER_NAME, configure
from youtube_uploader.paths import chrome_profile_dir, database_path, log_path, settings_path
from youtube_uploader.settings_store import SettingsStore


@dataclass
class AppContext:
    store: SettingsStore
    db: Database
    log: logging.Logger
    profile_dir: Path


def build_context() -> AppContext:
    configure(log_path())
    return AppContext(
        store=SettingsStore(settings_path()),
        db=Database(database_path()),
        log=logging.getLogger(LOGGER_NAME),
        profile_dir=chrome_profile_dir(),
    )
