"""Open the installed Google Chrome and keep the YouTube sign-in between runs.

The profile belongs to this app. The Google password is never typed, stored, or
requested. If Google shows a check or CAPTCHA, the upload waits.
"""

from __future__ import annotations

from pathlib import Path

from youtube_uploader.constants import STUDIO_HOME, UPLOAD_URL
from youtube_uploader.hashing import Stopped
from youtube_uploader.models import UploadRequest, UploadResult
from youtube_uploader.safety import is_video_file
from youtube_uploader.studio import NeedsUser, StudioAutomator, UploadHooks


class ChromeMissing(Exception):
    """Google Chrome is not installed, so the upload cannot start."""


class ChromeClosed(Exception):
    """Chrome closed before YouTube confirmed the upload."""


class ChromeBrowser:
    def __init__(
        self,
        profile_dir: Path,
        channel: str | None = "chrome",
        headless: bool = False,
        studio_url: str = STUDIO_HOME,
        upload_url: str = UPLOAD_URL,
        poll_s: float = 2.0,
    ) -> None:
        self.profile_dir = Path(profile_dir)
        self.channel = channel
        self.headless = headless
        self.studio_url = studio_url
        self.upload_url = upload_url
        self.poll_s = poll_s
        self._playwright = None
        self._context = None
        self._page = None

    def upload(self, request: UploadRequest, hooks: UploadHooks) -> UploadResult:
        if not is_video_file(request.file_path, request.folder):
            return UploadResult(
                kind="failed",
                message="Refused to upload a file outside the selected folder.",
            )
        try:
            page = self.page()
            hooks.on_log("Opening YouTube Studio in Chrome.")
            page.goto(self.studio_url, wait_until="domcontentloaded", timeout=60_000)
            StudioAutomator(page, hooks, poll_s=self.poll_s).wait_until_ready()
            if self.upload_url != self.studio_url:
                page.goto(self.upload_url, wait_until="domcontentloaded", timeout=60_000)
                StudioAutomator(page, hooks, poll_s=self.poll_s).wait_until_ready()
            return StudioAutomator(page, hooks, poll_s=self.poll_s).complete_upload(request)
        except NeedsUser as exc:
            return UploadResult(kind="needs_user", message=str(exc))
        except Stopped:
            return UploadResult(kind="stopped", message="Stopped. The file was not deleted.")
        except (ChromeClosed, ChromeMissing):
            raise
        except Exception as exc:
            if _is_closed_error(exc):
                raise ChromeClosed(str(exc)) from exc
            if _is_chrome_missing(exc):
                raise ChromeMissing(
                    "Google Chrome is not installed. Install Chrome from google.com/chrome, then open this app again."
                ) from exc
            return UploadResult(
                kind="retryable",
                message=f"Could not start the upload. The file was not deleted. {exc}",
            )

    def open_studio(self, hooks: UploadHooks) -> str:
        try:
            page = self.page()
            hooks.on_log("Opening YouTube Studio so you can sign in.")
            page.goto(self.studio_url, wait_until="domcontentloaded", timeout=60_000)
            StudioAutomator(page, hooks, poll_s=self.poll_s).wait_until_ready()
            hooks.on_log("YouTube Studio is open. Your sign-in is saved in this app's Chrome profile.")
            return "ready"
        except NeedsUser as exc:
            hooks.on_need_user(str(exc))
            return "needs_user"
        except Stopped:
            return "stopped"
        except Exception as exc:
            if _is_chrome_missing(exc):
                raise ChromeMissing(
                    "Google Chrome is not installed. Install Chrome from google.com/chrome, then open this app again."
                ) from exc
            if _is_closed_error(exc):
                raise ChromeClosed(str(exc)) from exc
            raise

    def page(self):
        if self._context is None:
            self._launch()
        assert self._context is not None
        try:
            if self._page is None or self._page.is_closed():
                pages = [item for item in self._context.pages if not item.is_closed()]
                self._page = pages[0] if pages else self._context.new_page()
        except Exception as exc:
            if not _is_closed_error(exc):
                raise
            self.close()
            self._launch()
            assert self._context is not None
            pages = [item for item in self._context.pages if not item.is_closed()]
            self._page = pages[0] if pages else self._context.new_page()
        return self._page

    def close(self) -> None:
        context = self._context
        playwright = self._playwright
        self._context = None
        self._playwright = None
        self._page = None
        if context is not None:
            try:
                context.close()
            except Exception:
                pass
        if playwright is not None:
            try:
                playwright.stop()
            except Exception:
                pass

    def _launch(self) -> None:
        from playwright.sync_api import sync_playwright

        self.profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = sync_playwright().start()
        kwargs: dict = {
            "user_data_dir": str(self.profile_dir),
            "headless": self.headless,
            "viewport": {"width": 1440, "height": 900},
            "accept_downloads": False,
            "args": [
                "--disable-session-crashed-bubble",
                "--hide-crash-restore-bubble",
                "--no-first-run",
                "--no-default-browser-check",
            ],
            # Lets the person sign in to Google in this window. It does not solve CAPTCHA
            # or skip account verification. Those still pause the upload.
            "ignore_default_args": ["--enable-automation"],
        }
        if self.channel:
            kwargs["channel"] = self.channel
        try:
            self._context = self._playwright.chromium.launch_persistent_context(**kwargs)
        except Exception as exc:
            self.close()
            if _is_chrome_missing(exc):
                raise ChromeMissing(
                    "Google Chrome is not installed. Install Chrome from google.com/chrome, then open this app again."
                ) from exc
            raise
        self._context.set_default_timeout(20_000)
        self._context.set_default_navigation_timeout(60_000)


def _is_closed_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return any(
        phrase in text
        for phrase in (
            "target closed",
            "target page",
            "browser has been closed",
            "context closed",
            "has been closed",
        )
    )


def _is_chrome_missing(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "chrome" in text and ("not found" in text or "executable doesn't exist" in text or "failed to launch" in text)
