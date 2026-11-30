"""SQLite upload history – prevents duplicate uploads and tracks status."""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from .paths import database_path


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


@dataclass
class VideoRecord:
    id: int
    filename: str
    filepath: str
    file_size: int
    file_mtime: float
    status: str
    title: str
    description: str
    youtube_id: str
    youtube_url: str
    error: str
    created_at: str
    updated_at: str
    uploaded_at: str
    deleted_local: int


class Database:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path or database_path()
        self._lock = threading.RLock()
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(str(self._path), timeout=30)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA foreign_keys=ON")
            try:
                yield conn
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS videos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    filename TEXT NOT NULL,
                    filepath TEXT NOT NULL,
                    file_size INTEGER NOT NULL DEFAULT 0,
                    file_mtime REAL NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'Waiting',
                    title TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    youtube_id TEXT NOT NULL DEFAULT '',
                    youtube_url TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    uploaded_at TEXT NOT NULL DEFAULT '',
                    deleted_local INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(filepath)
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    video_id INTEGER,
                    level TEXT NOT NULL,
                    message TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(video_id) REFERENCES videos(id)
                )
                """
            )

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> VideoRecord:
        return VideoRecord(**dict(row))

    def upsert_waiting(self, filepath: Path, file_size: int, file_mtime: float) -> VideoRecord:
        now = utc_now()
        fp = str(filepath)
        with self._conn() as conn:
            existing = conn.execute(
                "SELECT * FROM videos WHERE filepath = ?", (fp,)
            ).fetchone()
            if existing:
                # Do not reset terminal success states when rescanning.
                if existing["status"] in ("Published", "Uploading", "Processing"):
                    conn.execute(
                        """
                        UPDATE videos
                        SET file_size = ?, file_mtime = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (file_size, file_mtime, now, existing["id"]),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE videos
                        SET filename = ?, file_size = ?, file_mtime = ?,
                            status = CASE WHEN status = 'Failed' THEN 'Waiting' ELSE status END,
                            updated_at = ?, deleted_local = 0
                        WHERE id = ?
                        """,
                        (filepath.name, file_size, file_mtime, now, existing["id"]),
                    )
                row = conn.execute("SELECT * FROM videos WHERE id = ?", (existing["id"],)).fetchone()
                return self._row_to_record(row)

            cur = conn.execute(
                """
                INSERT INTO videos (
                    filename, filepath, file_size, file_mtime, status,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, 'Waiting', ?, ?)
                """,
                (filepath.name, fp, file_size, file_mtime, now, now),
            )
            row = conn.execute("SELECT * FROM videos WHERE id = ?", (cur.lastrowid,)).fetchone()
            return self._row_to_record(row)

    def get_by_filepath(self, filepath: str) -> Optional[VideoRecord]:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM videos WHERE filepath = ?", (filepath,)
            ).fetchone()
            return self._row_to_record(row) if row else None

    def get_by_id(self, video_id: int) -> Optional[VideoRecord]:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
            return self._row_to_record(row) if row else None

    def list_videos(self) -> list[VideoRecord]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM videos ORDER BY filename COLLATE NOCASE ASC"
            ).fetchall()
            return [self._row_to_record(r) for r in rows]

    def next_waiting(self) -> Optional[VideoRecord]:
        with self._conn() as conn:
            row = conn.execute(
                """
                SELECT * FROM videos
                WHERE status = 'Waiting' AND deleted_local = 0
                ORDER BY filename COLLATE NOCASE ASC
                LIMIT 1
                """
            ).fetchone()
            return self._row_to_record(row) if row else None

    def set_status(
        self,
        video_id: int,
        status: str,
        *,
        error: str | None = None,
        title: str | None = None,
        description: str | None = None,
        youtube_id: str | None = None,
        youtube_url: str | None = None,
        deleted_local: int | None = None,
    ) -> VideoRecord:
        now = utc_now()
        with self._conn() as conn:
            fields = ["status = ?", "updated_at = ?"]
            values: list[object] = [status, now]
            if error is not None:
                fields.append("error = ?")
                values.append(error)
            if title is not None:
                fields.append("title = ?")
                values.append(title)
            if description is not None:
                fields.append("description = ?")
                values.append(description)
            if youtube_id is not None:
                fields.append("youtube_id = ?")
                values.append(youtube_id)
            if youtube_url is not None:
                fields.append("youtube_url = ?")
                values.append(youtube_url)
            if deleted_local is not None:
                fields.append("deleted_local = ?")
                values.append(deleted_local)
            if status == "Published":
                fields.append("uploaded_at = ?")
                values.append(now)
            values.append(video_id)
            conn.execute(
                f"UPDATE videos SET {', '.join(fields)} WHERE id = ?",
                values,
            )
            row = conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
            return self._row_to_record(row)

    def mark_deleted_local(self, video_id: int) -> None:
        self.set_status(video_id, "Published", deleted_local=1)

    def was_successfully_uploaded(self, filepath: str) -> bool:
        rec = self.get_by_filepath(filepath)
        return bool(rec and rec.status == "Published" and rec.youtube_id)

    def counts(self) -> dict[str, int]:
        with self._conn() as conn:
            total = conn.execute(
                "SELECT COUNT(*) FROM videos WHERE deleted_local = 0 OR status != 'Published'"
            ).fetchone()[0]
            # Prefer counting files currently tracked that still exist conceptually
            published = conn.execute(
                "SELECT COUNT(*) FROM videos WHERE status = 'Published'"
            ).fetchone()[0]
            waiting = conn.execute(
                "SELECT COUNT(*) FROM videos WHERE status = 'Waiting'"
            ).fetchone()[0]
            failed = conn.execute(
                "SELECT COUNT(*) FROM videos WHERE status = 'Failed'"
            ).fetchone()[0]
            uploading = conn.execute(
                "SELECT COUNT(*) FROM videos WHERE status IN ('Uploading', 'Processing')"
            ).fetchone()[0]
            return {
                "total": int(total),
                "published": int(published),
                "waiting": int(waiting),
                "failed": int(failed),
                "uploading": int(uploading),
            }

    def log_event(self, level: str, message: str, video_id: int | None = None) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO events (video_id, level, message, created_at) VALUES (?, ?, ?, ?)",
                (video_id, level, message, utc_now()),
            )

    def prune_missing(self, existing_paths: set[str]) -> int:
        """Remove Waiting/Failed rows whose files no longer exist (keep Published history)."""
        removed = 0
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, filepath, status FROM videos WHERE status IN ('Waiting', 'Failed')"
            ).fetchall()
            for row in rows:
                if row["filepath"] not in existing_paths:
                    conn.execute("DELETE FROM videos WHERE id = ?", (row["id"],))
                    removed += 1
        return removed
