"""Data records passed between the database, the queue, and Chrome."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Settings:
    folder: str
    title_template: str = "{filename}"
    description_template: str = ""
    auto_sequence: bool = False
    auto_delete: bool = False
    visibility: str = "private"
    made_for_kids: bool = False
    max_retries: int = 2
    window_x: int | None = None
    window_y: int | None = None
    window_width: int = 1180
    window_height: int = 1040


@dataclass
class UploadRequest:
    file_path: Path
    folder: Path
    title: str
    description: str
    visibility: str
    made_for_kids: bool


@dataclass
class UploadResult:
    kind: str
    message: str = ""
    video_id: str = ""
    video_url: str = ""

    @property
    def ok(self) -> bool:
        return self.kind == "success"


@dataclass
class VideoRecord:
    id: int
    filename: str
    file_path: str
    path_key: str
    file_size: int
    mtime_ns: int
    sha256: str | None
    status: str
    error: str | None
    title: str | None
    youtube_video_id: str | None
    youtube_url: str | None
    upload_started_at: str | None
    upload_completed_at: str | None
    deleted_at: str | None
    delete_pending: int
    attempts: int
    created_at: str
    updated_at: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> VideoRecord:
        keys = row.keys()
        data = {name: row[name] for name in cls.__dataclass_fields__ if name in keys}
        return cls(**data)


@dataclass
class QueueItem:
    filename: str
    path: str
    path_key: str
    record_id: int | None
    size: int
    status: str
    uploaded_at: str | None
    error: str | None
    youtube_url: str | None
    in_folder: bool
