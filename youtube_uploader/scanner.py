"""Find video files that sit directly in the selected folder."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from youtube_uploader.safety import is_video_file
from youtube_uploader.util import natural_key


@dataclass(frozen=True)
class ScannedVideo:
    path: Path
    size: int
    mtime_ns: int


def scan_folder(folder: Path | None) -> list[ScannedVideo]:
    if folder is None or not folder.is_dir():
        return []
    found: list[ScannedVideo] = []
    try:
        entries = list(folder.iterdir())
    except OSError:
        return []
    for entry in entries:
        if not is_video_file(entry, folder):
            continue
        try:
            stat = entry.stat()
        except OSError:
            continue
        found.append(ScannedVideo(path=entry.resolve(), size=stat.st_size, mtime_ns=stat.st_mtime_ns))
    found.sort(key=lambda item: natural_key(item.path.name))
    return found
