"""Background jobs for Chrome and the upload queue.

Playwright is used only on this thread.
"""

from __future__ import annotations

import queue
from collections.abc import Callable

from PySide6.QtCore import QThread, Signal

from youtube_uploader.browser import ChromeBrowser, ChromeClosed, ChromeMissing
from youtube_uploader.context import AppContext
from youtube_uploader.control import RunControl
from youtube_uploader.models import Settings
from youtube_uploader.orchestrator import Orchestrator, OrchestratorCallbacks
from youtube_uploader.studio import UploadHooks


class Worker(QThread):
    banner = Signal(str, str)
    progress = Signal(int, str)
    stage = Signal(str, str)
    queue_changed = Signal()
    need_user = Signal(str)
    idle = Signal()
    failed = Signal(str)

    def __init__(self, ctx: AppContext, settings_getter: Callable[[], Settings]) -> None:
        super().__init__()
        self.ctx = ctx
        self.settings_getter = settings_getter
        self.control = RunControl()
        self.jobs: queue.Queue[dict | None] = queue.Queue()
        self._quitting = False
        self._browser: ChromeBrowser | None = None

    def submit(self, job: dict) -> None:
        self.jobs.put(job)

    def shutdown(self) -> None:
        self._quitting = True
        self.control.stop()
        self.jobs.put(None)

    def run(self) -> None:
        try:
            while True:
                job = self.jobs.get()
                if job is None or self._quitting:
                    break
                self.control.reset()
                try:
                    self._run_job(job)
                except ChromeMissing as exc:
                    self.ctx.log.error("%s", exc)
                    self.failed.emit(str(exc))
                except Exception as exc:
                    self.ctx.log.exception("Job failed")
                    self.failed.emit(
                        "Something went wrong. The videos in your folder were not deleted.\n\n"
                        f"{exc}"
                    )
                finally:
                    self.idle.emit()
        finally:
            if self._browser is not None:
                self._browser.close()
                self._browser = None

    def _run_job(self, job: dict) -> None:
        kind = job.get("type")
        callbacks = _Callbacks(self)
        if kind == "recover":
            Orchestrator(self.ctx.db, self.settings_getter, _IdleBrowser(), self.control, callbacks).retry_pending_deletes()
            return
        browser = self._browser_session()
        if kind == "studio":
            browser.open_studio(self._hooks(callbacks))
            callbacks.log("You can return to this window and start an upload whenever you are signed in.")
            return
        if kind == "upload":
            Orchestrator(
                self.ctx.db,
                self.settings_getter,
                browser,
                self.control,
                callbacks,
            ).run(force_one=bool(job.get("force_one")))
            return
        self.ctx.log.error("Unknown job %s", kind)

    def _browser_session(self) -> ChromeBrowser:
        if self._browser is None:
            self._browser = ChromeBrowser(self.ctx.profile_dir)
        return self._browser

    def _hooks(self, callbacks: _Callbacks) -> UploadHooks:
        return UploadHooks(
            control=self.control,
            on_log=callbacks.log,
            on_progress=callbacks.progress,
            on_stage=lambda _status: None,
            on_video_seen=lambda *_args: None,
            on_need_user=callbacks.need_user,
            interactive=True,
        )


class _Callbacks(OrchestratorCallbacks):
    def __init__(self, worker: Worker) -> None:
        self.worker = worker

    def log(self, message: str) -> None:
        self.worker.ctx.log.info(message)

    def banner(self, message: str) -> None:
        self.worker.banner.emit(message, "info")

    def stage(self, filename: str, status: str) -> None:
        self.worker.stage.emit(filename, status)

    def progress(self, percent: int, detail: str) -> None:
        self.worker.progress.emit(percent, detail)

    def queue_changed(self) -> None:
        self.worker.queue_changed.emit()

    def need_user(self, message: str) -> None:
        self.worker.ctx.log.info(message)
        self.worker.need_user.emit(message)


class _IdleBrowser:
    """Placeholder used while finishing a removal. It never opens Chrome."""

    def upload(self, request: object, hooks: object) -> None:
        raise ChromeClosed("Chrome was not started.")

    def close(self) -> None:
        return None
