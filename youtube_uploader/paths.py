"""Locations for settings, the database, logs, and the Chrome profile."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def app_data_dir() -> Path:
    override = os.environ.get("YTA_APPDATA")
    if override:
        path = Path(override)
    elif sys.platform == "win32":
        root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        path = root / "YouTubeAutoUploader"
    else:
        root = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
        path = root / "YouTubeAutoUploader"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_path() -> Path:
    return app_data_dir() / "settings.json"


def database_path() -> Path:
    return app_data_dir() / "library.db"


def log_path() -> Path:
    folder = app_data_dir() / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "uploader.log"


def chrome_profile_dir() -> Path:
    path = app_data_dir() / "chrome-profile"
    path.mkdir(parents=True, exist_ok=True)
    return path
