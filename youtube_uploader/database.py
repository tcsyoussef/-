"""SQLite history of every video this app has seen."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

from youtube_uploader.constants import (
    STATUS_FAILED,
    STATUS_PROCESSING,
    STATUS_PUBLISHED,
    STATUS_UPLOADING,
    STATUS_WAITING,
)
from youtube_uploader.models import VideoRecord
from youtube_uploader.util import canonical_path, now_iso


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _migrate(self) -> None:
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS videos (
                    id INTEGER PRIMARY KEY,
                    filename TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    path_key TEXT NOT NULL UNIQUE,
                    file_size INTEGER NOT NULL,
                    mtime_ns INTEGER NOT NULL,
                    sha256 TEXT,
                    status TEXT NOT NULL,
                    error TEXT,
                    title TEXT,
                    youtube_video_id TEXT,
                    youtube_url TEXT,
                    upload_started_at TEXT,
                    upload_completed_at TEXT,
                    deleted_at TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_videos_sha ON videos(sha256)")
            self._conn.execute("CREATE INDEX IF NOT EXISTS idx_videos_status ON videos(status)")
            columns = {row[1] for row in self._conn.execute("PRAGMA table_info(videos)")}
            if "delete_pending" not in columns:
                self._conn.execute(
                    "ALTER TABLE videos ADD COLUMN delete_pending INTEGER NOT NULL DEFAULT 0"
                )
            self._conn.commit()

    def get(self, record_id: int) -> VideoRecord | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM videos WHERE id=?", (record_id,)).fetchone()
        return VideoRecord.from_row(row) if row else None

    def find_by_path_key(self, path_key: str) -> VideoRecord | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM videos WHERE path_key=?", (path_key,)).fetchone()
        return VideoRecord.from_row(row) if row else None

    def find_by_path(self, path: Path) -> VideoRecord | None:
        return self.find_by_path_key(canonical_path(path))

    def find_published_by_hash(self, sha256: str) -> VideoRecord | None:
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM videos
                WHERE sha256=? AND status=?
                ORDER BY id DESC
                LIMIT 1
                """,
                (sha256, STATUS_PUBLISHED),
            ).fetchone()
        return VideoRecord.from_row(row) if row else None

    def pending_deletes(self) -> list[VideoRecord]:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM videos
                WHERE delete_pending=1 AND deleted_at IS NULL
                ORDER BY id
                """
            ).fetchall()
        return [VideoRecord.from_row(row) for row in rows]

    def published_records(self) -> list[VideoRecord]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM videos WHERE status=? ORDER BY upload_completed_at DESC, id DESC",
                (STATUS_PUBLISHED,),
            ).fetchall()
        return [VideoRecord.from_row(row) for row in rows]

    def count_published(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM videos WHERE status=?",
                (STATUS_PUBLISHED,),
            ).fetchone()
        return int(row["n"]) if row else 0

    def ensure_record(self, path: Path, sha256: str | None = None) -> VideoRecord:
        key = canonical_path(path)
        stat = path.stat()
        now = now_iso()
        with self._lock:
            row = self._conn.execute("SELECT * FROM videos WHERE path_key=?", (key,)).fetchone()
            if row is None:
                self._conn.execute(
                    """
                    INSERT INTO videos (
                        filename, file_path, path_key, file_size, mtime_ns, sha256, status,
                        attempts, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        path.name,
                        str(path),
                        key,
                        stat.st_size,
                        stat.st_mtime_ns,
                        sha256,
                        STATUS_WAITING,
                        now,
                        now,
                    ),
                )
            else:
                self._conn.execute(
                    """
                    UPDATE videos
                    SET filename=?, file_path=?, file_size=?, mtime_ns=?,
                        sha256=COALESCE(?, sha256), updated_at=?
                    WHERE path_key=?
                    """,
                    (path.name, str(path), stat.st_size, stat.st_mtime_ns, sha256, now, key),
                )
            self._conn.commit()
            stored = self._conn.execute("SELECT * FROM videos WHERE path_key=?", (key,)).fetchone()
        return VideoRecord.from_row(stored)

    def mark_uploading(self, record_id: int, sha256: str, title: str) -> None:
        now = now_iso()
        with self._lock:
            self._conn.execute(
                """
                UPDATE videos
                SET status=?, sha256=?, title=?, error=NULL, attempts=attempts+1,
                    upload_started_at=?, updated_at=?
                WHERE id=?
                """,
                (STATUS_UPLOADING, sha256, title, now, now, record_id),
            )
            self._conn.commit()

    def set_status(self, record_id: int, status: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE videos SET status=?, updated_at=? WHERE id=?",
                (status, now_iso(), record_id),
            )
            self._conn.commit()

    def set_link(self, record_id: int, video_id: str, video_url: str) -> None:
        if not video_id:
            return
        with self._lock:
            self._conn.execute(
                """
                UPDATE videos
                SET youtube_video_id=?, youtube_url=?, updated_at=?
                WHERE id=?
                """,
                (video_id, video_url, now_iso(), record_id),
            )
            self._conn.commit()

    def reopen_for_new_content(self, record_id: int) -> None:
        """The file bytes changed, so a previous YouTube link no longer applies."""
        with self._lock:
            self._conn.execute(
                """
                UPDATE videos
                SET status=?, youtube_video_id=NULL, youtube_url=NULL, sha256=NULL,
                    delete_pending=0, deleted_at=NULL, error=NULL, updated_at=?
                WHERE id=?
                """,
                (STATUS_WAITING, now_iso(), record_id),
            )
            self._conn.commit()

    def clear_link(self, record_id: int) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE videos
                SET youtube_video_id=NULL, youtube_url=NULL, status=?, error=NULL, updated_at=?
                WHERE id=? AND status!=?
                """,
                (STATUS_WAITING, now_iso(), record_id, STATUS_PUBLISHED),
            )
            self._conn.commit()

    def mark_published(
        self,
        record_id: int,
        *,
        title: str,
        sha256: str,
        video_id: str,
        video_url: str,
        delete_after: bool,
    ) -> None:
        now = now_iso()
        with self._lock:
            self._conn.execute(
                """
                UPDATE videos
                SET status=?, title=?, sha256=?, youtube_video_id=?, youtube_url=?,
                    error=NULL, upload_completed_at=?, delete_pending=?, updated_at=?
                WHERE id=?
                """,
                (
                    STATUS_PUBLISHED,
                    title,
                    sha256,
                    video_id,
                    video_url,
                    now,
                    1 if delete_after else 0,
                    now,
                    record_id,
                ),
            )
            self._conn.commit()

    def mark_duplicate(self, path: Path, sha256: str, existing: VideoRecord) -> VideoRecord:
        record = self.ensure_record(path, sha256)
        now = now_iso()
        with self._lock:
            self._conn.execute(
                """
                UPDATE videos
                SET status=?, sha256=?, youtube_video_id=?, youtube_url=?, title=COALESCE(title, ?),
                    error=NULL, upload_completed_at=COALESCE(upload_completed_at, ?), updated_at=?
                WHERE id=?
                """,
                (
                    STATUS_PUBLISHED,
                    sha256,
                    existing.youtube_video_id,
                    existing.youtube_url,
                    existing.title,
                    existing.upload_completed_at or now,
                    now,
                    record.id,
                ),
            )
            self._conn.commit()
        stored = self.get(record.id)
        assert stored is not None
        return stored

    def mark_failed(
        self,
        record_id: int,
        message: str,
        video_id: str = "",
        video_url: str = "",
    ) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE videos
                SET status=?, error=?,
                    youtube_video_id=COALESCE(NULLIF(?, ''), youtube_video_id),
                    youtube_url=COALESCE(NULLIF(?, ''), youtube_url),
                    updated_at=?
                WHERE id=?
                """,
                (STATUS_FAILED, message, video_id, video_url, now_iso(), record_id),
            )
            self._conn.commit()

    def mark_stopped(self, record_id: int, message: str) -> None:
        self.mark_failed(record_id, message)

    def set_note(self, record_id: int, message: str) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE videos SET error=?, updated_at=? WHERE id=?",
                (message, now_iso(), record_id),
            )
            self._conn.commit()

    def mark_deleted(self, record_id: int) -> None:
        with self._lock:
            self._conn.execute(
                """
                UPDATE videos
                SET deleted_at=?, delete_pending=0, updated_at=?
                WHERE id=?
                """,
                (now_iso(), now_iso(), record_id),
            )
            self._conn.commit()

    def clear_delete_pending(self, record_id: int) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE videos SET delete_pending=0, updated_at=? WHERE id=?",
                (now_iso(), record_id),
            )
            self._conn.commit()

    def allow_reupload(self, record_id: int) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT status FROM videos WHERE id=?", (record_id,)).fetchone()
            if row is None or row["status"] == STATUS_PUBLISHED:
                return False
            self._conn.execute(
                """
                UPDATE videos
                SET status=?, youtube_video_id=NULL, youtube_url=NULL, error=NULL, updated_at=?
                WHERE id=?
                """,
                (STATUS_WAITING, now_iso(), record_id),
            )
            self._conn.commit()
        return True

    def fail_interrupted(self) -> list[str]:
        """Mark in-progress rows as failed. Does not delete files or clear YouTube links."""
        message = (
            "The app stopped before YouTube confirmed this upload. The file was not deleted."
        )
        with self._lock:
            rows = self._conn.execute(
                "SELECT filename FROM videos WHERE status IN (?, ?)",
                (STATUS_UPLOADING, STATUS_PROCESSING),
            ).fetchall()
            if not rows:
                return []
            self._conn.execute(
                """
                UPDATE videos
                SET status=?, error=?, updated_at=?
                WHERE status IN (?, ?)
                """,
                (STATUS_FAILED, message, now_iso(), STATUS_UPLOADING, STATUS_PROCESSING),
            )
            self._conn.commit()
        return [row["filename"] for row in rows]
