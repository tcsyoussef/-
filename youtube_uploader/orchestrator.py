"""Choose the next video, upload it once, and remove it only after confirmation."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from youtube_uploader.browser import ChromeClosed
from youtube_uploader.constants import STATUS_FAILED, STATUS_PROCESSING, STATUS_PUBLISHED, STATUS_UPLOADING, STATUS_WAITING
from youtube_uploader.control import RunControl
from youtube_uploader.database import Database
from youtube_uploader.hashing import Stopped, sha256_file
from youtube_uploader.models import Settings, UploadRequest, UploadResult, VideoRecord
from youtube_uploader.safety import evaluate_deletion, is_video_file, is_within_directory, move_to_trash, verify_publish_result
from youtube_uploader.scanner import scan_folder
from youtube_uploader.studio import UploadHooks
from youtube_uploader.templates import render_description, render_title


class OrchestratorCallbacks:
    def log(self, message: str) -> None:
        return None

    def banner(self, message: str) -> None:
        return None

    def stage(self, filename: str, status: str) -> None:
        return None

    def progress(self, percent: int, detail: str) -> None:
        return None

    def queue_changed(self) -> None:
        return None

    def need_user(self, message: str) -> None:
        return None


class Orchestrator:
    def __init__(
        self,
        db: Database,
        settings_getter: Callable[[], Settings],
        browser: object,
        control: RunControl,
        callbacks: OrchestratorCallbacks,
    ) -> None:
        self.db = db
        self.settings_getter = settings_getter
        self.browser = browser
        self.control = control
        self.callbacks = callbacks

    def run(self, force_one: bool) -> str:
        self.retry_pending_deletes()
        if self.control.stopped:
            return "stopped"
        while not self.control.stopped:
            settings = self.settings_getter()
            folder = self._folder(settings)
            if folder is None:
                self.callbacks.banner("Choose a folder that contains your videos.")
                self.callbacks.log("No video folder is selected.")
                return "idle"
            path = self.next_path(folder)
            if path is None:
                self.callbacks.log("No videos are waiting.")
                self.callbacks.banner("No videos are waiting in that folder.")
                return "idle"
            outcome = self.upload_one(path, folder)
            self.callbacks.queue_changed()
            if outcome in {"stopped", "chrome", "halt"}:
                return outcome
            if force_one or not self.settings_getter().auto_sequence:
                return "idle"
        return "stopped"

    def next_path(self, folder: Path) -> Path | None:
        for video in scan_folder(folder):
            if self._eligible(video.path, video.size, video.mtime_ns):
                return video.path
        return None

    def upload_one(self, path: Path, folder: Path) -> str:
        path = path.resolve()
        if not is_video_file(path, folder):
            self.callbacks.log(f"Skipped {path.name}. Only videos inside the selected folder can be uploaded.")
            return "failed"

        if not self.control.wait_if_paused():
            return "stopped"

        self.callbacks.stage(path.name, STATUS_UPLOADING)
        self.callbacks.log(f"Checking {path.name} so it is not uploaded twice.")
        try:
            digest = sha256_file(
                path,
                self.control,
                lambda percent: self.callbacks.progress(percent, f"Checking {path.name} ({percent}%)"),
            )
        except Stopped:
            self.callbacks.log(f"Stopped while checking {path.name}. The file was not deleted.")
            return "stopped"
        except OSError as exc:
            self.callbacks.log(f"Could not read {path.name}. The file was not deleted. {exc}")
            self.callbacks.banner(f"Could not read {path.name}. The file was not deleted.")
            return "failed"

        published = self.db.find_published_by_hash(digest)
        if published is not None:
            self.db.mark_duplicate(path, digest, published)
            message = (
                f"{path.name} matches a video that was already uploaded. "
                "It was not uploaded again and was left in the folder."
            )
            if published.youtube_url:
                message = f"{message} {published.youtube_url}"
            self.callbacks.log(message)
            self.callbacks.banner(message)
            self.callbacks.stage(path.name, STATUS_PUBLISHED)
            self.callbacks.queue_changed()
            return "skipped"

        record = self.db.ensure_record(path, digest)
        if record.sha256 and record.sha256 != digest:
            previous = record.youtube_url or record.youtube_video_id or ""
            self.callbacks.log(f"{path.name} changed since the last attempt. Previous link: {previous}".rstrip())
            self.db.reopen_for_new_content(record.id)
            record = self.db.ensure_record(path, digest)
        elif record.youtube_video_id and record.sha256 == digest and record.status != STATUS_PUBLISHED:
            message = (
                f"{path.name} was already sent to YouTube, but publishing was not confirmed. "
                "It will not be uploaded again. "
                "If it is not on your channel, select it and click Allow re-upload."
            )
            if record.youtube_url:
                message = f"{message} {record.youtube_url}"
            self.callbacks.log(message)
            self.callbacks.banner(message)
            self.callbacks.queue_changed()
            return "skipped"

        settings = self.settings_getter()
        title, title_cut = render_title(settings.title_template, path.name)
        description, description_cut = render_description(settings.description_template, path.name)
        if title_cut:
            self.callbacks.log(f"The title was shortened to {len(title)} characters for YouTube.")
        if description_cut:
            self.callbacks.log("The description was shortened to 5000 characters for YouTube.")

        attempts = max(1, settings.max_retries + 1)
        result = UploadResult(kind="failed", message="The upload did not start. The file was not deleted.")
        for attempt in range(attempts):
            if attempt:
                self.callbacks.log(f"Trying {path.name} again ({attempt + 1} of {attempts}).")
                if not self._sleep(min(8, 2 * attempt)):
                    self.db.mark_stopped(record.id, "Stopped. The file was not deleted.")
                    return "stopped"
            result = self._attempt(path, folder, record, digest, title, description, settings)
            if result.kind != "retryable":
                break
        return self._apply_result(path, folder, record.id, digest, title, result)

    def retry_pending_deletes(self) -> None:
        settings = self.settings_getter()
        if not settings.auto_delete:
            return
        folder = self._folder(settings)
        if folder is None:
            return
        for record in self.db.pending_deletes():
            if self.control.stopped:
                return
            if not record.sha256:
                continue
            path = Path(record.file_path)
            if path.exists() and not is_within_directory(path, folder):
                self.callbacks.log(f"{record.filename} is outside the current folder, so it was left in place.")
                continue
            try:
                self._finish_delete(record, folder, record.sha256)
            except Stopped:
                self.callbacks.log("Stopped before moving a confirmed video. The file is still in the folder.")
                return

    def _attempt(
        self,
        path: Path,
        folder: Path,
        record: VideoRecord,
        digest: str,
        title: str,
        description: str,
        settings: Settings,
    ) -> UploadResult:
        self.db.mark_uploading(record.id, digest, title)
        self.callbacks.stage(path.name, STATUS_UPLOADING)
        self.callbacks.queue_changed()
        self.callbacks.log(f"Uploading {path.name}.")
        request = UploadRequest(
            file_path=path,
            folder=folder,
            title=title,
            description=description,
            visibility=settings.visibility,
            made_for_kids=settings.made_for_kids,
        )
        hooks = UploadHooks(
            control=self.control,
            on_log=self.callbacks.log,
            on_progress=self.callbacks.progress,
            on_stage=lambda status, filename=path.name, record_id=record.id: self._on_stage(record_id, filename, status),
            on_video_seen=lambda video_id, url, record_id=record.id: self._on_video_seen(record_id, video_id, url),
            on_need_user=self.callbacks.need_user,
            interactive=True,
        )
        try:
            return self.browser.upload(request, hooks)  # type: ignore[attr-defined]
        except ChromeClosed as exc:
            self.db.mark_failed(
                record.id,
                f"Chrome closed before YouTube confirmed the upload. The file was not deleted. {exc}",
            )
            self.callbacks.banner("Chrome closed. The video file was not deleted.")
            self.callbacks.queue_changed()
            return UploadResult(kind="chrome", message="Chrome closed. The file was not deleted.")
        except Stopped:
            self.db.mark_stopped(record.id, "Stopped. The file was not deleted.")
            return UploadResult(kind="stopped", message="Stopped. The file was not deleted.")
        except Exception as exc:
            self.callbacks.log(f"Unexpected error while uploading {path.name}. The file was not deleted. {exc}")
            return UploadResult(
                kind="failed",
                message=f"Unexpected error. The file was not deleted. {exc}",
            )

    def _apply_result(
        self,
        path: Path,
        folder: Path,
        record_id: int,
        digest: str,
        title: str,
        result: UploadResult,
    ) -> str:
        if result.kind == "stopped":
            self.db.mark_stopped(record_id, result.message or "Stopped. The file was not deleted.")
            self.callbacks.queue_changed()
            return "stopped"
        if result.kind == "chrome":
            return "chrome"
        if result.kind == "needs_user":
            self.db.mark_failed(record_id, result.message or "YouTube needs you to continue in Chrome. The file was not deleted.")
            # Keep it eligible when no video id was stored. mark_failed sets failed,
            # and failed rows without a video id are picked up on the next Start.
            self.callbacks.banner(result.message)
            self.callbacks.queue_changed()
            return "halt"
        if result.kind == "success":
            ok, reason = verify_publish_result(result.kind, result.video_id, result.video_url)
            if not ok:
                self.db.mark_failed(record_id, reason, result.video_id, result.video_url)
                self.callbacks.banner(reason)
                self.callbacks.log(reason)
                self.callbacks.queue_changed()
                return "failed"
            delete_after = self.settings_getter().auto_delete
            self.db.mark_published(
                record_id,
                title=title,
                sha256=digest,
                video_id=result.video_id,
                video_url=result.video_url,
                delete_after=delete_after,
            )
            self.callbacks.stage(path.name, STATUS_PUBLISHED)
            self.callbacks.log(f"YouTube confirmed {path.name}. {result.video_url}")
            self.callbacks.queue_changed()
            if not delete_after:
                self.callbacks.log("Automatic removal is off. The file stays in the folder.")
                return "published"
            record = self.db.get(record_id)
            if record is None:
                return "published"
            try:
                self._finish_delete(record, folder, digest)
            except Stopped:
                self.callbacks.log("Stopped before moving the file. It is still in the folder.")
                return "stopped"
            return "published"

        message = result.message or "The upload failed. The file was not deleted."
        self.db.mark_failed(record_id, message, result.video_id, result.video_url)
        self.callbacks.log(message)
        self.callbacks.banner(message)
        self.callbacks.queue_changed()
        if result.kind == "retryable":
            self.callbacks.banner(
                "Could not reach YouTube. Nothing was deleted. Click Start Upload to try again."
            )
            return "halt"
        return "failed"

    def _finish_delete(self, record: VideoRecord, folder: Path, expected_sha256: str) -> None:
        fresh = self.db.get(record.id) or record
        path = Path(fresh.file_path)
        if not path.exists():
            self.db.mark_deleted(fresh.id)
            self.callbacks.log(f"{fresh.filename} is already gone from the folder.")
            self.callbacks.queue_changed()
            return
        decision = evaluate_deletion(
            auto_delete=True,
            record=fresh,
            folder=folder,
            expected_sha256=expected_sha256,
        )
        if not decision.allowed:
            self.db.clear_delete_pending(fresh.id)
            self.db.set_note(fresh.id, decision.reason)
            self.callbacks.log(decision.reason)
            self.callbacks.queue_changed()
            return
        current = sha256_file(path, self.control, None)
        if current != expected_sha256:
            note = "Published, but the file changed and was not removed."
            self.db.clear_delete_pending(fresh.id)
            self.db.set_note(fresh.id, note)
            self.callbacks.log(note)
            self.callbacks.queue_changed()
            return
        try:
            move_to_trash(path)
        except Exception as exc:
            note = f"Published, but the file could not be moved to the Recycle Bin. {exc}"
            self.db.set_note(fresh.id, note)
            self.callbacks.log(note)
            self.callbacks.queue_changed()
            return
        if path.exists():
            note = "Published, but the file is still in the folder."
            self.db.set_note(fresh.id, note)
            self.callbacks.log(note)
            self.callbacks.queue_changed()
            return
        self.db.mark_deleted(fresh.id)
        self.callbacks.log(f"Moved {path.name} to the Recycle Bin.")
        self.callbacks.queue_changed()

    def _on_stage(self, record_id: int, filename: str, status: str) -> None:
        record = self.db.get(record_id)
        if record is not None and record.status != status and status in {STATUS_UPLOADING, STATUS_PROCESSING}:
            self.db.set_status(record_id, status)
            self.callbacks.queue_changed()
        self.callbacks.stage(filename, status)

    def _on_video_seen(self, record_id: int, video_id: str, url: str) -> None:
        record = self.db.get(record_id)
        if record is not None and record.youtube_video_id == video_id and (record.youtube_url or "") == url:
            return
        self.db.set_link(record_id, video_id, url)
        self.callbacks.queue_changed()

    def _eligible(self, path: Path, size: int, mtime_ns: int) -> bool:
        record = self.db.find_by_path(path)
        if record is None:
            return True
        if record.youtube_video_id and record.status != STATUS_PUBLISHED:
            return False
        if record.status == STATUS_PUBLISHED and record.file_size == size and record.mtime_ns == mtime_ns:
            return False
        if record.status in {STATUS_UPLOADING, STATUS_PROCESSING}:
            return False
        return record.status in {STATUS_WAITING, STATUS_FAILED, STATUS_PUBLISHED} or record.status == STATUS_WAITING

    def _folder(self, settings: Settings) -> Path | None:
        if not settings.folder:
            return None
        folder = Path(settings.folder)
        if not folder.is_dir():
            return None
        return folder

    def _sleep(self, seconds: float) -> bool:
        deadline = time.time() + seconds
        while time.time() < deadline:
            if not self.control.wait_if_paused():
                return False
            time.sleep(0.1)
        return True
