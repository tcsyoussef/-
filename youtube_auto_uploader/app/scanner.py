"""Scan the video folder and sync with the local database."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .database import Database, VideoRecord
from .logger import get_logger
from .paths import VIDEO_EXTENSIONS

log = get_logger()


@dataclass
class ScanResult:
    videos: list[VideoRecord]
    total: int
    waiting: int
    published: int
    failed: int
    uploading: int


def has_video_extension(path: Path) -> bool:
    return path.suffix.lower() in VIDEO_EXTENSIONS


def is_video_file(path: Path) -> bool:
    return has_video_extension(path) and path.is_file()


def scan_folder(folder: str | Path, db: Database) -> ScanResult:
    root = Path(folder)
    if not root.exists() or not root.is_dir():
        log.warning("Video folder not found: %s", root)
        return ScanResult([], 0, 0, 0, 0, 0)

    existing: set[str] = set()
    for path in sorted(root.iterdir(), key=lambda p: p.name.lower()):
        if not is_video_file(path):
            continue
        try:
            stat = path.stat()
        except OSError as exc:
            log.error("Cannot stat %s: %s", path, exc)
            continue
        # Skip zero-byte files (likely incomplete copies)
        if stat.st_size <= 0:
            log.warning("Skipping empty file: %s", path.name)
            continue
        existing.add(str(path))
        db.upsert_waiting(path, stat.st_size, stat.st_mtime)

    db.prune_missing(existing)

    # Only show records that still have a local file OR were published (history).
    videos: list[VideoRecord] = []
    for rec in db.list_videos():
        if rec.status == "Published" or Path(rec.filepath).exists():
            # Prefer live folder listing order for active files
            if Path(rec.filepath).exists() or rec.status == "Published":
                videos.append(rec)

    # Keep queue focused on files still in folder + recent published history
    active = [v for v in videos if Path(v.filepath).exists()]
    history = [v for v in videos if not Path(v.filepath).exists() and v.status == "Published"]
    # Show active first, then last 50 published for reference
    combined = active + history[-50:]

    counts = {
        "total": len(active),
        "waiting": sum(1 for v in active if v.status == "Waiting"),
        "published": sum(1 for v in active if v.status == "Published")
        + sum(1 for v in history if v.status == "Published"),
        "failed": sum(1 for v in active if v.status == "Failed"),
        "uploading": sum(1 for v in active if v.status in ("Uploading", "Processing")),
    }
    # published count from DB is more accurate for dashboard "uploaded successfully"
    db_counts = db.counts()
    return ScanResult(
        videos=combined,
        total=counts["total"],
        waiting=counts["waiting"],
        published=db_counts["published"],
        failed=counts["failed"],
        uploading=counts["uploading"],
    )


def format_size(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{num_bytes} B"
