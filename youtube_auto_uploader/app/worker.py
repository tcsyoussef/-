"""Background upload worker running Playwright off the Qt UI thread."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QThread, Signal, Slot

from .config import SettingsStore
from .database import Database
from .logger import get_logger
from .scanner import scan_folder
from .uploader import YouTubeUploader

log = get_logger()


class UploadWorker(QObject):
    progress = Signal(str, int, str)  # stage, percent, detail
    status = Signal(str)
    video_updated = Signal()
    manual_required = Signal(str)
    finished_one = Signal(bool, str)  # success, message
    log_line = Signal(str, str)

    def __init__(self, settings_store: SettingsStore, db: Database) -> None:
        super().__init__()
        self.settings_store = settings_store
        self.db = db
        self._stop = threading.Event()
        self._pause = threading.Event()
        self._manual_event = threading.Event()
        self._manual_ok = False
        self._mode = "idle"  # idle | once | sequential
        self._uploader: Optional[YouTubeUploader] = None
        self._lock = threading.Lock()

    def request_stop(self) -> None:
        self._stop.set()
        self._pause.clear()
        self._manual_ok = False
        self._manual_event.set()

    def request_pause(self) -> None:
        self._pause.set()
        self.status.emit("Paused")

    def request_resume(self) -> None:
        self._pause.clear()
        self.status.emit("Resumed")

    def answer_manual(self, ok: bool) -> None:
        self._manual_ok = ok
        self._manual_event.set()

    def set_mode(self, mode: str) -> None:
        self._mode = mode

    def _wait_manual(self, message: str) -> bool:
        self._manual_event.clear()
        self.manual_required.emit(message)
        self.status.emit("Waiting for manual action…")
        while not self._manual_event.wait(0.5):
            if self._stop.is_set():
                return False
        return self._manual_ok and not self._stop.is_set()

    def _safe_delete(self, filepath: Path, video_id: int, youtube_id: str) -> bool:
        """Delete only after verified publish. Never delete on failure."""
        settings = self.settings_store.settings
        if not settings.auto_delete:
            log.info("Auto-delete disabled – keeping %s", filepath.name)
            return False
        if not youtube_id:
            log.error("Refusing delete: missing YouTube ID for %s", filepath.name)
            return False
        rec = self.db.get_by_id(video_id)
        if not rec or rec.status != "Published" or rec.youtube_id != youtube_id:
            log.error("Refusing delete: DB verification failed for %s", filepath.name)
            return False
        folder = Path(settings.video_folder).resolve()
        try:
            resolved = filepath.resolve()
        except OSError:
            log.error("Refusing delete: cannot resolve path %s", filepath)
            return False
        if folder not in resolved.parents and resolved.parent != folder:
            log.error("Refusing delete: file outside video folder: %s", resolved)
            return False
        if resolved.suffix.lower() not in {
            ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv",
            ".webm", ".m4v", ".mpeg", ".mpg", ".3gp",
        }:
            log.error("Refusing delete: unexpected extension %s", resolved.suffix)
            return False
        try:
            resolved.unlink()
            self.db.mark_deleted_local(video_id)
            log.info("Deleted local file after verified publish: %s", resolved.name)
            self.log_line.emit("INFO", f"Deleted local file: {resolved.name}")
            return True
        except OSError as exc:
            log.error("Delete failed (file preserved): %s", exc)
            self.log_line.emit("ERROR", f"Delete failed – file preserved: {exc}")
            return False

    def _upload_one(self, force_id: Optional[int] = None) -> bool:
        settings = self.settings_store.settings
        scan_folder(settings.video_folder, self.db)

        if force_id is not None:
            rec = self.db.get_by_id(force_id)
        else:
            rec = self.db.next_waiting()

        if not rec:
            self.status.emit("No videos waiting")
            self.finished_one.emit(False, "No videos waiting in the queue")
            return False

        path = Path(rec.filepath)
        if not path.is_file():
            self.db.set_status(rec.id, "Failed", error="File missing on disk")
            self.video_updated.emit()
            self.finished_one.emit(False, f"File missing: {rec.filename}")
            return False

        # Duplicate guard
        if self.db.was_successfully_uploaded(str(path)) and rec.youtube_id:
            self.status.emit("Already uploaded – skipping")
            self.finished_one.emit(False, f"Already uploaded: {rec.filename}")
            return False

        title = settings.apply_template(settings.general_title, rec.filename)
        description = settings.apply_template(settings.general_description, rec.filename)
        if not title.strip():
            title = Path(rec.filename).stem

        self.db.set_status(
            rec.id,
            "Uploading",
            error="",
            title=title,
            description=description,
        )
        self.video_updated.emit()
        self.status.emit(f"Uploading: {rec.filename}")
        self.log_line.emit("INFO", f"Starting upload: {rec.filename}")

        def on_progress(stage: str, pct: int, detail: str) -> None:
            self.progress.emit(stage, pct, detail)
            if stage in ("upload", "details", "publish"):
                mapped = {
                    "upload": "Uploading",
                    "details": "Processing",
                    "publish": "Processing",
                }.get(stage, "Uploading")
                # Soft status updates without hammering DB
                if pct % 20 == 0 or stage != "upload":
                    try:
                        self.db.set_status(rec.id, mapped)
                        self.video_updated.emit()
                    except Exception:
                        pass

        uploader = self._uploader
        if uploader is None:
            uploader = YouTubeUploader(
                channel=settings.chrome_channel,
                on_progress=on_progress,
                on_manual=self._wait_manual,
                stop_flag=self._stop.is_set,
                pause_flag=self._pause.is_set,
            )
            self._uploader = uploader
        else:
            uploader.on_progress = on_progress
            uploader.on_manual = self._wait_manual
            uploader.stop_flag = self._stop.is_set
            uploader.pause_flag = self._pause.is_set

        result = uploader.upload_video(
            path,
            title=title,
            description=description,
            visibility=settings.visibility,
        )

        if self._stop.is_set() and not result.success:
            self.db.set_status(rec.id, "Waiting", error="Stopped by user")
            self.video_updated.emit()
            self.finished_one.emit(False, "Stopped")
            return False

        if result.success and result.youtube_id:
            self.db.set_status(
                rec.id,
                "Published",
                error="",
                youtube_id=result.youtube_id,
                youtube_url=result.youtube_url,
            )
            self.db.log_event("INFO", f"Published {result.youtube_url}", rec.id)
            self.video_updated.emit()
            self._safe_delete(path, rec.id, result.youtube_id)
            self.video_updated.emit()
            self.finished_one.emit(True, f"Published: {result.youtube_url}")
            self.log_line.emit("INFO", f"Published OK: {rec.filename} → {result.youtube_url}")
            return True

        # FAILURE – never delete
        err = result.error or "Upload failed"
        self.db.set_status(rec.id, "Failed", error=err)
        self.db.log_event("ERROR", err, rec.id)
        self.video_updated.emit()
        self.finished_one.emit(False, err)
        self.log_line.emit("ERROR", f"Failed (file preserved): {rec.filename} – {err}")
        return False

    @Slot()
    def run_once(self) -> None:
        self._stop.clear()
        self._pause.clear()
        self._mode = "once"
        try:
            self._upload_one()
        finally:
            self.status.emit("Idle")
            self._mode = "idle"

    @Slot()
    def run_sequential(self) -> None:
        self._stop.clear()
        self._pause.clear()
        self._mode = "sequential"
        try:
            while not self._stop.is_set():
                settings = self.settings_store.settings
                scan_folder(settings.video_folder, self.db)
                rec = self.db.next_waiting()
                if not rec:
                    self.status.emit("Queue empty – done")
                    self.log_line.emit("INFO", "All waiting videos processed")
                    break
                ok = self._upload_one()
                if self._stop.is_set():
                    break
                if not ok:
                    # On failure, stop sequential to avoid hammering
                    self.status.emit("Stopped after failure")
                    break
                if not settings.auto_sequential and self._mode == "sequential":
                    # Still continue if started via Start Upload with auto_sequential
                    pass
                time.sleep(1.5)
        finally:
            self.status.emit("Idle")
            self._mode = "idle"

    @Slot()
    def open_studio(self) -> None:
        self._stop.clear()
        try:
            settings = self.settings_store.settings
            if self._uploader is None:
                self._uploader = YouTubeUploader(
                    channel=settings.chrome_channel,
                    on_progress=lambda s, p, d: self.progress.emit(s, p, d),
                    on_manual=self._wait_manual,
                    stop_flag=self._stop.is_set,
                    pause_flag=self._pause.is_set,
                )
            self.status.emit("Opening YouTube Studio…")
            self._uploader.open_studio()
            self.status.emit("YouTube Studio open")
        except Exception as exc:
            log.exception("Open studio failed")
            self.status.emit(f"Error: {exc}")
            self.log_line.emit("ERROR", str(exc))

    def shutdown_browser(self) -> None:
        with self._lock:
            if self._uploader:
                try:
                    self._uploader.stop()
                except Exception:
                    pass
                self._uploader = None


class WorkerController:
    """Owns the QThread lifecycle for the upload worker."""

    def __init__(self, settings_store: SettingsStore, db: Database) -> None:
        self.thread = QThread()
        self.worker = UploadWorker(settings_store, db)
        self.worker.moveToThread(self.thread)
        self.thread.start()

    def shutdown(self) -> None:
        self.worker.request_stop()
        self.worker.shutdown_browser()
        self.thread.quit()
        self.thread.wait(8000)
