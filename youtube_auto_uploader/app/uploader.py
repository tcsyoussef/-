"""YouTube Studio upload automation via Playwright + installed Google Chrome."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from playwright.sync_api import (
    BrowserContext,
    Page,
    Playwright,
    TimeoutError as PlaywrightTimeout,
    sync_playwright,
)

from .logger import get_logger
from .paths import chrome_profile_dir

log = get_logger()

ProgressCallback = Callable[[str, int, str], None]  # stage, percent, detail
ManualWaitCallback = Callable[[str], bool]  # message -> continue?


STUDIO_URL = "https://studio.youtube.com/"
UPLOAD_URL = "https://www.youtube.com/upload"


@dataclass
class UploadResult:
    success: bool
    youtube_id: str = ""
    youtube_url: str = ""
    error: str = ""
    stage: str = ""


class YouTubeUploader:
    """Automates YouTube Studio uploads with a persistent Chrome profile."""

    def __init__(
        self,
        *,
        channel: str = "chrome",
        on_progress: Optional[ProgressCallback] = None,
        on_manual: Optional[ManualWaitCallback] = None,
        stop_flag: Optional[Callable[[], bool]] = None,
        pause_flag: Optional[Callable[[], bool]] = None,
    ) -> None:
        self.channel = channel
        self.on_progress = on_progress or (lambda *_: None)
        self.on_manual = on_manual
        self.stop_flag = stop_flag or (lambda: False)
        self.pause_flag = pause_flag or (lambda: False)
        self._playwright: Optional[Playwright] = None
        self._context: Optional[BrowserContext] = None
        self._page: Optional[Page] = None

    # ------------------------------------------------------------------ lifecycle
    def start(self) -> None:
        if self._context:
            return
        self._progress("browser", 0, "Starting Google Chrome…")
        self._playwright = sync_playwright().start()
        profile = str(chrome_profile_dir())
        try:
            self._context = self._playwright.chromium.launch_persistent_context(
                user_data_dir=profile,
                channel=self.channel,
                headless=False,
                accept_downloads=True,
                viewport={"width": 1400, "height": 900},
                args=[
                    "--disable-blink-features=AutomationControlled",
                    "--start-maximized",
                ],
                ignore_default_args=["--enable-automation"],
            )
        except Exception as exc:
            # Fallback: Chromium bundled with Playwright if Chrome channel missing
            log.warning("Chrome channel launch failed (%s); trying Chromium.", exc)
            self._context = self._playwright.chromium.launch_persistent_context(
                user_data_dir=profile,
                headless=False,
                accept_downloads=True,
                viewport={"width": 1400, "height": 900},
            )
        if self._context.pages:
            self._page = self._context.pages[0]
        else:
            self._page = self._context.new_page()
        self._progress("browser", 100, "Browser ready")

    def stop(self) -> None:
        try:
            if self._context:
                self._context.close()
        except Exception as exc:
            log.debug("Context close: %s", exc)
        finally:
            self._context = None
            self._page = None
        try:
            if self._playwright:
                self._playwright.stop()
        except Exception as exc:
            log.debug("Playwright stop: %s", exc)
        finally:
            self._playwright = None

    def open_studio(self) -> None:
        self.start()
        assert self._page
        self._page.goto(STUDIO_URL, wait_until="domcontentloaded", timeout=120_000)
        self._ensure_logged_in()

    # ------------------------------------------------------------------ helpers
    def _progress(self, stage: str, percent: int, detail: str) -> None:
        log.info("[%s %s%%] %s", stage, percent, detail)
        self.on_progress(stage, percent, detail)

    def _check_control(self) -> None:
        if self.stop_flag():
            raise RuntimeError("Upload stopped by user")
        while self.pause_flag():
            if self.stop_flag():
                raise RuntimeError("Upload stopped by user")
            time.sleep(0.4)

    def _ensure_logged_in(self) -> None:
        assert self._page
        page = self._page
        page.wait_for_timeout(1500)
        url = page.url.lower()
        # Sign-in indicators
        needs_login = (
            "accounts.google.com" in url
            or "ServiceLogin" in page.url
            or page.locator("input[type='email']").count() > 0
            and "google" in url
        )
        # Studio create button presence ≈ logged in
        create_btn = page.locator(
            "#create-icon, ytcp-button#create-icon, button[aria-label*='Create'], "
            "#upload-icon, ytcp-button#upload-icon"
        )
        if create_btn.count() == 0 and (
            needs_login
            or page.locator("text=/Sign in/i").count() > 0
            or page.locator("a[href*='ServiceLogin']").count() > 0
        ):
            msg = (
                "Please sign in to your Google/YouTube account in the Chrome window. "
                "When YouTube Studio is fully loaded, click Resume in the app."
            )
            self._progress("auth", 0, msg)
            if self.on_manual:
                ok = self.on_manual(msg)
                if not ok:
                    raise RuntimeError("Sign-in cancelled")
            else:
                # Poll until studio create button appears (up to 10 minutes)
                deadline = time.time() + 600
                while time.time() < deadline:
                    self._check_control()
                    if create_btn.count() > 0 or "studio.youtube.com" in page.url.lower():
                        if create_btn.count() > 0:
                            break
                    page.wait_for_timeout(2000)
                else:
                    raise RuntimeError("Timed out waiting for YouTube sign-in")
        # Final soft check
        page.goto(STUDIO_URL, wait_until="domcontentloaded", timeout=120_000)
        page.wait_for_timeout(2000)

    def _click_first(self, selectors: list[str], timeout: int = 15_000) -> bool:
        assert self._page
        page = self._page
        deadline = time.time() + timeout / 1000
        while time.time() < deadline:
            self._check_control()
            for sel in selectors:
                loc = page.locator(sel).first
                try:
                    if loc.count() > 0 and loc.is_visible():
                        loc.click(timeout=5000)
                        return True
                except Exception:
                    continue
            page.wait_for_timeout(400)
        return False

    def _fill_first(self, selectors: list[str], text: str, timeout: int = 15_000) -> bool:
        assert self._page
        page = self._page
        deadline = time.time() + timeout / 1000
        while time.time() < deadline:
            self._check_control()
            for sel in selectors:
                loc = page.locator(sel).first
                try:
                    if loc.count() > 0 and loc.is_visible():
                        loc.click(timeout=3000)
                        # contenteditable divs need special handling
                        tag = loc.evaluate("el => el.getAttribute('contenteditable')")
                        if tag:
                            loc.fill("")
                            loc.press_sequentially(text, delay=5)
                        else:
                            loc.fill(text)
                        return True
                except Exception:
                    continue
            page.wait_for_timeout(400)
        return False

    def _set_visibility(self, visibility: str) -> None:
        assert self._page
        page = self._page
        mapping = {
            "public": ["PUBLIC", "Public"],
            "unlisted": ["UNLISTED", "Unlisted"],
            "private": ["PRIVATE", "Private", "Draft"],
        }
        labels = mapping.get(visibility.lower(), mapping["public"])
        # Radio buttons on visibility step
        for label in labels:
            selectors = [
                f"tp-yt-paper-radio-button[name='{label}']",
                f"#radioLabel:has-text('{label.title() if label.isupper() else label}')",
                f"tp-yt-paper-radio-button:has-text('{label.title() if label.isupper() else label}')",
                f"ytcp-ve:has-text('{label.title() if label.isupper() else label}') tp-yt-paper-radio-button",
            ]
            if self._click_first(selectors, timeout=4000):
                return
        # Fallback: click text
        for label in labels:
            try:
                page.get_by_text(label.title() if label.isupper() else label, exact=True).first.click(
                    timeout=3000
                )
                return
            except Exception:
                continue
        log.warning("Could not set visibility to %s – leaving YouTube default", visibility)

    def _extract_video_id(self) -> str:
        assert self._page
        page = self._page
        # From URL
        m = re.search(r"[?&]v=([a-zA-Z0-9_-]{11})", page.url)
        if m:
            return m.group(1)
        m = re.search(r"/video/([a-zA-Z0-9_-]{11})", page.url)
        if m:
            return m.group(1)
        # From share / details link in dialog
        try:
            hrefs = page.locator("a[href*='youtu'], a[href*='watch?v=']").all()
            for h in hrefs:
                href = h.get_attribute("href") or ""
                m = re.search(r"(?:v=|youtu\.be/)([a-zA-Z0-9_-]{11})", href)
                if m:
                    return m.group(1)
        except Exception:
            pass
        # From page content
        try:
            content = page.content()
            m = re.search(r"https://youtu\.be/([a-zA-Z0-9_-]{11})", content)
            if m:
                return m.group(1)
            m = re.search(r"watch\?v=([a-zA-Z0-9_-]{11})", content)
            if m:
                return m.group(1)
        except Exception:
            pass
        return ""

    def _wait_upload_complete(self, timeout_sec: int = 7200) -> None:
        """Wait until YouTube reports upload finished (not still uploading bytes)."""
        assert self._page
        page = self._page
        self._progress("upload", 10, "Uploading file to YouTube…")
        deadline = time.time() + timeout_sec
        last_pct = 10
        while time.time() < deadline:
            self._check_control()
            # Hard failure checks
            err = page.locator(
                "text=/upload failed|couldn't upload|something went wrong|error uploading/i"
            )
            if err.count() > 0:
                try:
                    if err.first.is_visible():
                        raise RuntimeError("YouTube reported an upload error")
                except PlaywrightTimeout:
                    pass

            # Progress text like "50% uploaded" / "Uploading 50%"
            try:
                body_text = page.inner_text("body", timeout=3000)
            except Exception:
                body_text = ""

            pct_match = re.search(
                r"(\d{1,3})\s*%\s*(uploaded|upload)", body_text, re.IGNORECASE
            )
            if not pct_match:
                pct_match = re.search(
                    r"(uploaded|upload)\s*(\d{1,3})\s*%", body_text, re.IGNORECASE
                )
                if pct_match:
                    pct = int(pct_match.group(2))
                else:
                    pct = None
            else:
                pct = int(pct_match.group(1))

            if pct is not None:
                mapped = max(10, min(90, pct))
                if mapped != last_pct:
                    last_pct = mapped
                    self._progress("upload", mapped, f"Upload progress {pct}%")

            # Completion signals
            done_signals = [
                "Checks complete",
                "Finished processing",
                "Upload complete",
                "Uploads complete",
                "Processing abandoned",  # rare but means bytes are up
                "Video processing",
                "HD processing",
                "Copyright check",
                "Checks in progress",
            ]
            still_uploading = bool(
                re.search(r"\d+\s*%\s*uploaded|uploading\s+\d|remaining", body_text, re.I)
            )
            # "Upload complete" or SD available / checks started means bytes done
            bytes_done = any(s.lower() in body_text.lower() for s in done_signals) or (
                "upload complete" in body_text.lower()
            )
            # Also: publish/done button enabled often means upload finished
            done_btn = page.locator(
                "#done-button:not([disabled]), "
                "ytcp-button#done-button:not([aria-disabled='true']), "
                "#publish-button:not([disabled])"
            )
            if bytes_done and not still_uploading:
                self._progress("upload", 95, "File upload finished – waiting for checks…")
                return
            if done_btn.count() > 0:
                try:
                    if done_btn.first.is_enabled():
                        # Extra: if still showing "Uploading xx%" keep waiting
                        if not still_uploading or (pct is not None and pct >= 100):
                            self._progress("upload", 95, "Upload appears complete")
                            return
                except Exception:
                    pass
            # Percent 100
            if pct is not None and pct >= 100:
                self._progress("upload", 95, "Upload 100%")
                return

            page.wait_for_timeout(1500)
        raise RuntimeError("Timed out waiting for YouTube upload to finish")

    def _click_through_details(self, title: str, description: str, visibility: str) -> None:
        assert self._page
        page = self._page
        self._progress("details", 40, "Filling title and description…")

        # Title
        title_ok = self._fill_first(
            [
                "#textbox[aria-label*='Title']",
                "div#textbox[contenteditable='true']",
                "#title-textarea #textbox",
                "ytcp-social-suggestions-textbox#title-textarea div#textbox",
                "#title-textarea div[contenteditable='true']",
            ],
            title[:100],
            timeout=30_000,
        )
        if not title_ok:
            # Try get_by_label
            try:
                page.get_by_label(re.compile("title", re.I)).first.fill(title[:100])
                title_ok = True
            except Exception:
                pass
        if not title_ok:
            raise RuntimeError("Could not fill video title – YouTube UI may have changed")

        # Description
        if description:
            desc_ok = self._fill_first(
                [
                    "#textbox[aria-label*='Description']",
                    "#description-textarea #textbox",
                    "ytcp-social-suggestions-textbox#description-textarea div#textbox",
                    "#description-textarea div[contenteditable='true']",
                ],
                description[:5000],
                timeout=15_000,
            )
            if not desc_ok:
                log.warning("Could not fill description – continuing")

        # Not for kids – required radio often blocks Next
        self._click_first(
            [
                "tp-yt-paper-radio-button[name='VIDEO_MADE_FOR_KIDS_NOT_MFK']",
                "#radioContainer >> text=No",
                "tp-yt-paper-radio-button:has-text('No, it\\'s not made for kids')",
                "text=No, it's not made for kids",
            ],
            timeout=8_000,
        )

        # Advance Next through steps until Visibility
        for step in range(6):
            self._check_control()
            # Detect visibility step
            body = ""
            try:
                body = page.inner_text("body", timeout=3000)
            except Exception:
                pass
            if re.search(r"\bVisibility\b", body) and (
                "Public" in body or "Private" in body or "Unlisted" in body
            ):
                # Likely on last step
                if "Save or publish" in body or "visibility" in body.lower():
                    break

            next_clicked = self._click_first(
                [
                    "#next-button:not([disabled])",
                    "ytcp-button#next-button:not([aria-disabled='true'])",
                    "button:has-text('Next')",
                ],
                timeout=5_000,
            )
            if not next_clicked:
                break
            page.wait_for_timeout(800)

        self._progress("details", 70, f"Setting visibility to {visibility}…")
        self._set_visibility(visibility)

    def _publish(self) -> str:
        assert self._page
        page = self._page
        self._progress("publish", 80, "Publishing / saving…")

        video_id = self._extract_video_id()

        published = self._click_first(
            [
                "#done-button:not([disabled])",
                "ytcp-button#done-button",
                "#publish-button:not([disabled])",
                "button:has-text('Publish')",
                "ytcp-button:has-text('Publish')",
                "ytcp-button:has-text('Save')",
                "button:has-text('Save')",
            ],
            timeout=30_000,
        )
        if not published:
            raise RuntimeError("Could not click Publish/Save – upload may be incomplete")

        page.wait_for_timeout(2500)

        # Confirmation dialogs: "Share", "Video published", close
        self._click_first(
            [
                "ytcp-button:has-text('Close')",
                "#close-button",
                "button:has-text('Close')",
            ],
            timeout=8_000,
        )

        if not video_id:
            video_id = self._extract_video_id()

        # Verify success text
        try:
            body = page.inner_text("body", timeout=5000)
        except Exception:
            body = ""
        success_hints = [
            "Video published",
            "published",
            "saved as private",
            "Upload complete",
            "Processing",
        ]
        # If we have a video id, treat as verified success
        if video_id:
            return video_id

        if any(h.lower() in body.lower() for h in success_hints):
            # Still try to scrape id from studio content list
            page.wait_for_timeout(2000)
            video_id = self._extract_video_id()
            if video_id:
                return video_id
            raise RuntimeError(
                "Publish clicked but video ID could not be verified – file will NOT be deleted"
            )

        raise RuntimeError(
            "Could not verify publish success – file will NOT be deleted"
        )

    # ------------------------------------------------------------------ public API
    def upload_video(
        self,
        filepath: Path,
        title: str,
        description: str,
        visibility: str = "public",
    ) -> UploadResult:
        filepath = Path(filepath)
        if not filepath.is_file():
            return UploadResult(False, error=f"File not found: {filepath}", stage="precheck")

        try:
            self.start()
            assert self._page
            page = self._page
            self._check_control()

            self._progress("navigate", 5, "Opening YouTube Studio…")
            page.goto(STUDIO_URL, wait_until="domcontentloaded", timeout=120_000)
            self._ensure_logged_in()

            # Open upload dialog
            self._progress("navigate", 8, "Opening upload dialog…")
            opened = self._click_first(
                [
                    "#create-icon",
                    "ytcp-button#create-icon",
                    "ytcp-button[aria-label*='Create']",
                    "button[aria-label*='Create']",
                ],
                timeout=20_000,
            )
            if opened:
                self._click_first(
                    [
                        "#text-item-0",
                        "tp-yt-paper-item:has-text('Upload videos')",
                        "tp-yt-paper-item:has-text('Upload video')",
                        "yt-formatted-string:has-text('Upload videos')",
                        "text=Upload videos",
                    ],
                    timeout=10_000,
                )
            else:
                # Direct upload URL fallback
                page.goto(UPLOAD_URL, wait_until="domcontentloaded", timeout=120_000)
                page.wait_for_timeout(2000)

            # File input – YouTube keeps a hidden <input type=file>
            self._progress("upload", 10, f"Selecting file: {filepath.name}")
            file_input = page.locator("input[type='file']").first
            try:
                file_input.wait_for(state="attached", timeout=30_000)
            except PlaywrightTimeout:
                # Try clicking Select files button which mounts the input
                self._click_first(
                    [
                        "#select-files-button",
                        "ytcp-button#select-files-button",
                        "button:has-text('Select files')",
                        "ytcp-button:has-text('Select files')",
                    ],
                    timeout=10_000,
                )
                file_input = page.locator("input[type='file']").first
                file_input.wait_for(state="attached", timeout=30_000)

            file_input.set_input_files(str(filepath))
            page.wait_for_timeout(2000)

            # Details form appears after file is accepted
            self._click_through_details(title, description, visibility)
            self._wait_upload_complete()
            video_id = self._publish()

            url = f"https://youtu.be/{video_id}" if video_id else ""
            if not video_id:
                return UploadResult(
                    False,
                    error="Upload finished but video ID missing – file preserved",
                    stage="verify",
                )

            self._progress("done", 100, f"Published: {url}")
            return UploadResult(True, youtube_id=video_id, youtube_url=url, stage="done")

        except Exception as exc:
            log.exception("Upload failed for %s", filepath.name)
            return UploadResult(False, error=str(exc), stage="error")
