"""Persistent application settings."""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .paths import DEFAULT_VIDEO_FOLDER, settings_path


@dataclass
class AppSettings:
    video_folder: str = DEFAULT_VIDEO_FOLDER
    general_title: str = "{filename}"
    general_description: str = ""
    auto_delete: bool = True
    auto_sequential: bool = False
    visibility: str = "public"  # public | unlisted | private
    max_retries: int = 2
    headless: bool = False
    chrome_channel: str = "chrome"  # use installed Google Chrome
    window_geometry: str = ""

    def apply_template(self, template: str, filename: str) -> str:
        stem = Path(filename).stem
        return (template or "").replace("{filename}", stem)


class SettingsStore:
    """Thread-safe JSON settings store."""

    def __init__(self, path: Path | None = None) -> None:
        self._path = path or settings_path()
        self._lock = threading.RLock()
        self._settings = AppSettings()
        self.load()

    @property
    def settings(self) -> AppSettings:
        with self._lock:
            return self._settings

    def load(self) -> AppSettings:
        with self._lock:
            if self._path.exists():
                try:
                    raw: dict[str, Any] = json.loads(self._path.read_text(encoding="utf-8"))
                    known = {f.name for f in AppSettings.__dataclass_fields__.values()}  # type: ignore[attr-defined]
                    filtered = {k: v for k, v in raw.items() if k in known}
                    self._settings = AppSettings(**filtered)
                except Exception:
                    self._settings = AppSettings()
            else:
                self._settings = AppSettings()
                self.save()
            return self._settings

    def save(self) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(asdict(self._settings), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
            tmp.replace(self._path)

    def update(self, **kwargs: Any) -> AppSettings:
        with self._lock:
            data = asdict(self._settings)
            data.update(kwargs)
            self._settings = AppSettings(**data)
            self.save()
            return self._settings
