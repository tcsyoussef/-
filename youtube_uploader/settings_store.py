"""JSON settings that survive restarts."""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path

from youtube_uploader.constants import DEFAULT_FOLDER_WINDOWS, VISIBILITIES
from youtube_uploader.models import Settings


def default_settings() -> Settings:
    folder = DEFAULT_FOLDER_WINDOWS if sys.platform == "win32" else ""
    return Settings(folder=folder)


class SettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()

    def load(self) -> Settings:
        with self._lock:
            if not self.path.exists():
                return default_settings()
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                broken = self.path.with_suffix(".broken.json")
                try:
                    self.path.replace(broken)
                except OSError:
                    pass
                return default_settings()
            if not isinstance(data, dict):
                return default_settings()
            base = default_settings()
            visibility = str(data.get("visibility") or base.visibility)
            if visibility not in VISIBILITIES:
                visibility = "private"
            try:
                retries = int(data.get("max_retries", base.max_retries))
            except (TypeError, ValueError):
                retries = base.max_retries
            retries = max(0, min(5, retries))
            return Settings(
                folder=str(data.get("folder") if data.get("folder") is not None else base.folder),
                title_template=str(data.get("title_template") if data.get("title_template") is not None else base.title_template),
                description_template=str(data.get("description_template") or ""),
                auto_sequence=bool(data.get("auto_sequence", False)),
                auto_delete=bool(data.get("auto_delete", False)),
                visibility=visibility,
                made_for_kids=bool(data.get("made_for_kids", False)),
                max_retries=retries,
                window_x=_optional_int(data.get("window_x")),
                window_y=_optional_int(data.get("window_y")),
                window_width=_positive_int(data.get("window_width"), base.window_width),
                window_height=_positive_int(data.get("window_height"), base.window_height),
            )

    def save(self, settings: Settings) -> None:
        payload = {
            "folder": settings.folder,
            "title_template": settings.title_template,
            "description_template": settings.description_template,
            "auto_sequence": settings.auto_sequence,
            "auto_delete": settings.auto_delete,
            "visibility": settings.visibility,
            "made_for_kids": settings.made_for_kids,
            "max_retries": settings.max_retries,
            "window_x": settings.window_x,
            "window_y": settings.window_y,
            "window_width": settings.window_width,
            "window_height": settings.window_height,
        }
        text = json.dumps(payload, indent=2)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".json.tmp")
            temporary.write_text(text, encoding="utf-8")
            temporary.replace(self.path)


def _optional_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _positive_int(value: object, fallback: int) -> int:
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return fallback
    return number if number >= 640 else fallback
