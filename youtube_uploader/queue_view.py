"""Combine the folder scan with the upload history for the queue table."""

from __future__ import annotations

from pathlib import Path

from youtube_uploader.constants import STATUS_PUBLISHED, STATUS_WAITING
from youtube_uploader.database import Database
from youtube_uploader.models import QueueItem
from youtube_uploader.scanner import scan_folder
from youtube_uploader.util import canonical_path


def build_queue(folder: Path | None, db: Database) -> list[QueueItem]:
    items: list[QueueItem] = []
    seen: set[int] = set()
    videos = scan_folder(folder) if folder is not None else []
    for video in videos:
        record = db.find_by_path(video.path)
        status = record.status if record else STATUS_WAITING
        error = record.error if record else None
        uploaded_at = record.upload_completed_at if record else None
        url = record.youtube_url if record else None
        if (
            record
            and record.status == STATUS_PUBLISHED
            and (record.file_size != video.size or record.mtime_ns != video.mtime_ns)
        ):
            status = STATUS_WAITING
            error = "The file changed since the last upload."
        items.append(
            QueueItem(
                filename=video.path.name,
                path=str(video.path),
                path_key=canonical_path(video.path),
                record_id=record.id if record else None,
                size=video.size,
                status=status,
                uploaded_at=uploaded_at,
                error=error,
                youtube_url=url,
                in_folder=True,
            )
        )
        if record is not None:
            seen.add(record.id)

    folder_resolved = None
    if folder is not None and folder.is_dir():
        try:
            folder_resolved = folder.resolve()
        except OSError:
            folder_resolved = None

    for record in db.published_records():
        if record.id in seen:
            continue
        record_path = Path(record.file_path)
        if record_path.exists():
            if folder_resolved is None:
                continue
            try:
                if record_path.resolve().parent != folder_resolved:
                    continue
            except OSError:
                continue
        note = record.error or "Removed from folder"
        items.append(
            QueueItem(
                filename=record.filename,
                path=record.file_path,
                path_key=record.path_key,
                record_id=record.id,
                size=record.file_size,
                status=record.status,
                uploaded_at=record.upload_completed_at,
                error=note,
                youtube_url=record.youtube_url,
                in_folder=False,
            )
        )
    return items


def count_remaining(items: list[QueueItem]) -> int:
    return sum(1 for item in items if item.in_folder and item.status != STATUS_PUBLISHED)


def count_detected(items: list[QueueItem]) -> int:
    return sum(1 for item in items if item.in_folder)
