"""Drive the YouTube Studio upload window.

The long waits poll the page until YouTube's own status changes. They are not
fixed sleeps. Sign-in, CAPTCHA, and verification stop the run until the person
continues them in Chrome.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass

from youtube_uploader.constants import CONFIRM_WAIT_SECONDS, UPLOAD_WAIT_SECONDS, VIDEO_ID_PATTERN
from youtube_uploader.control import RunControl
from youtube_uploader.hashing import Stopped
from youtube_uploader.models import UploadRequest, UploadResult


class NeedsUser(Exception):
    """Google or YouTube is waiting for the person, and this run is not interactive."""


@dataclass
class UploadHooks:
    control: RunControl
    on_log: Callable[[str], None]
    on_progress: Callable[[int, str], None]
    on_stage: Callable[[str], None]
    on_video_seen: Callable[[str, str], None]
    on_need_user: Callable[[str], None]
    interactive: bool = True


_VIDEO_URL = re.compile(
    rf"(?:youtu\.be/|youtube\.com/watch\?v=|youtube\.com/shorts/|studio\.youtube\.com/video/)({VIDEO_ID_PATTERN})"
)

CAPTCHA_PHRASES = (
    "verify it's you",
    "unusual traffic",
    "confirm you're not a robot",
    "i'm not a robot",
)

ERROR_PHRASES = (
    "upload failed",
    "uploading failed",
    "daily upload limit",
    "upload limit reached",
    "unable to upload",
    "couldn't upload",
    "could not upload",
    "video failed to process",
    "something went wrong",
)

SUCCESS_PHRASES = (
    "video published",
    "your video is published",
    "video saved as private",
    "saved as private",
    "saved as unlisted",
    "saved as public",
    "video has been saved",
    "processing will continue",
    "we'll keep processing",
    "your video is now being processed",
)

SHELL_SELECTORS = (
    "#create-icon",
    "ytcp-button#create-icon",
    "#upload-dialog",
    "ytcp-uploads-dialog",
    "ytcp-uploads-file-picker",
)

FILE_INPUT_SELECTORS = (
    "ytcp-uploads-dialog input[type='file']",
    "ytcp-uploads-file-picker input[type='file']",
    "#upload-dialog input[type='file']",
    "input[type='file']",
)

CREATE_SELECTORS = (
    "#create-icon",
    "ytcp-button#create-icon",
    "ytcp-button[aria-label='Create']",
    "[aria-label='Create']",
)

UPLOAD_MENU_SELECTORS = (
    "#text-item-0",
    "tp-yt-paper-item#text-item-0",
    "text=Upload videos",
)

TITLE_SELECTORS = (
    "#title-textarea #textbox",
    "ytcp-social-suggestions-textbox#title-textarea #textbox",
    "ytcp-video-title #textbox",
)

DESCRIPTION_SELECTORS = (
    "#description-textarea #textbox",
    "ytcp-social-suggestions-textbox#description-textarea #textbox",
    "ytcp-video-description #textbox",
)

KIDS_NO = (
    "#not-made-for-kids",
    "tp-yt-paper-radio-button[name='VIDEO_MADE_FOR_KIDS_NOT_MFK']",
)

KIDS_YES = (
    "#made-for-kids",
    "tp-yt-paper-radio-button[name='VIDEO_MADE_FOR_KIDS_MFK']",
)

VISIBILITY_SELECTORS = {
    "private": ("#private-radio-button", "tp-yt-paper-radio-button[name='PRIVATE']"),
    "unlisted": ("#unlisted-radio-button", "tp-yt-paper-radio-button[name='UNLISTED']"),
    "public": ("#public-radio-button", "tp-yt-paper-radio-button[name='PUBLIC']"),
}

VISIBILITY_LABELS = {"private": "Private", "unlisted": "Unlisted", "public": "Public"}

DONE_SELECTORS = ("#done-button", "ytcp-button#done-button")
NEXT_SELECTORS = ("#next-button", "ytcp-button#next-button")

DIALOG_SELECTORS = ("ytcp-uploads-dialog", "#upload-dialog")

POST_PUBLISH_SELECTORS = (
    "ytcp-video-share-dialog",
    "ytcp-uploads-still-processing-dialog",
    "#confirmation",
)

READY_MESSAGES = {
    "login": (
        "Sign in to YouTube in the Chrome window. This app never asks for your password. "
        "When YouTube Studio is open, click Resume."
    ),
    "needs_user": (
        "Chrome is asking for a Google check, verification, or CAPTCHA. "
        "Finish it in the Chrome window, then click Resume. This app will not bypass it."
    ),
    "unknown": (
        "YouTube Studio did not open as expected. If Chrome is asking you to sign in or "
        "to confirm it's you, finish that, then click Resume."
    ),
}


def classify_page(url: str, text: str, has_studio_shell: bool) -> str:
    """Classify a browser page as ready, login, needs_user, or unknown."""
    url_l = (url or "").lower()
    text_l = (text or "").lower().replace("\u2019", "'")
    if any(phrase in text_l for phrase in CAPTCHA_PHRASES):
        return "needs_user"
    if "accounts.google.com" in url_l or "servicelogin" in url_l:
        return "login"
    if has_studio_shell:
        return "ready"
    if "sign in" in text_l:
        return "login"
    return "unknown"


def page_kind(page: object) -> str:
    url = _page_attr(page, "url")
    text = ""
    try:
        text = page.inner_text("body", timeout=3000)  # type: ignore[attr-defined]
    except Exception:
        text = ""
    has_shell = False
    for selector in SHELL_SELECTORS:
        try:
            if page.locator(selector).count():  # type: ignore[attr-defined]
                has_shell = True
                break
        except Exception:
            continue
    return classify_page(str(url or ""), text or "", has_shell)


def parse_percent(text: str) -> int | None:
    match = re.search(r"(\d+)\s*%", text or "")
    if not match:
        return None
    return max(0, min(100, int(match.group(1))))


def transfer_done(text: str) -> bool:
    lowered = (text or "").lower()
    if any(phrase in lowered for phrase in ERROR_PHRASES):
        return False
    if "upload complete" in lowered or "checks complete" in lowered:
        return True
    if "processing" in lowered and "uploading" not in lowered:
        return True
    percent = parse_percent(lowered)
    return percent is not None and percent >= 100 and "fail" not in lowered


def still_uploading(text: str) -> bool:
    lowered = (text or "").lower()
    if "uploading" not in lowered:
        return False
    percent = parse_percent(lowered)
    return percent is None or percent < 100


def has_error_text(text: str) -> bool:
    lowered = (text or "").lower()
    return any(phrase in lowered for phrase in ERROR_PHRASES)


def canonical_url(video_id: str, href: str) -> str:
    if href and video_id and video_id in href and href.startswith("https://"):
        return href.split()[0]
    if video_id:
        return f"https://youtu.be/{video_id}"
    return ""


def _page_attr(page: object, name: str) -> str:
    try:
        return str(getattr(page, name) or "")
    except Exception:
        return ""


def _is_closed_error(exc: BaseException) -> bool:
    text = str(exc).lower()
    return "target closed" in text or "target page" in text or "browser has been closed" in text or "context closed" in text


class StudioAutomator:
    def __init__(
        self,
        page: object,
        hooks: UploadHooks,
        poll_s: float = 2.0,
        upload_timeout_s: float = UPLOAD_WAIT_SECONDS,
        confirm_timeout_s: float = CONFIRM_WAIT_SECONDS,
    ) -> None:
        self.page = page
        self.hooks = hooks
        self.poll_s = poll_s
        self.upload_timeout_s = upload_timeout_s
        self.confirm_timeout_s = confirm_timeout_s
        self.made_for_kids = False
        self._enabled_since: float | None = None

    def wait_until_ready(self) -> None:
        while True:
            self._check_stop()
            if page_kind(self.page) == "ready":
                return
            kind = page_kind(self.page)
            self._ask_user(READY_MESSAGES.get(kind, READY_MESSAGES["unknown"]))
            deadline = time.time() + 15
            while time.time() < deadline:
                self._check_stop()
                if page_kind(self.page) == "ready":
                    return
                time.sleep(min(self.poll_s, 0.5))

    def complete_upload(self, request: UploadRequest) -> UploadResult:
        submitted = False
        try:
            self.made_for_kids = request.made_for_kids
            self._check_stop()
            self.hooks.on_log(f"Opening the upload window for {request.file_path.name}.")
            file_input = self._ensure_file_input()
            if file_input is None:
                return UploadResult(
                    kind="retryable",
                    message="The YouTube upload window did not open. The file was not deleted.",
                )
            self._check_stop()
            file_input.set_input_files(str(request.file_path))
            submitted = True
            self.hooks.on_stage("uploading")
            self.hooks.on_log("The video file was handed to YouTube. Waiting for the details form.")
            title_box = self._wait_visible(TITLE_SELECTORS, timeout=30)
            if title_box is None:
                return self._unfinished(submitted, "YouTube did not show the title box. The file was not deleted.")
            self._replace_text(title_box, request.title)
            description_box = self._first_visible(DESCRIPTION_SELECTORS)
            if description_box is not None:
                self._replace_text(description_box, request.description)
            else:
                self.hooks.on_log("The description box was not found. The title was filled.")
            if not self._advance_to_visibility():
                return self._unfinished(submitted, "Could not reach the publishing step. The file was not deleted.")
            if not self._select_visibility(request.visibility):
                return self._unfinished(submitted, "Could not set the publishing option. The file was not deleted.")
            self._remember_video_link()
            ready = self._wait_until_publishable()
            if ready == "error":
                return self._failed_after_submit("YouTube reported that the upload failed. The file was not deleted.")
            if ready == "timeout":
                return self._failed_after_submit(
                    "Timed out waiting for YouTube to finish the upload. The file was not deleted."
                )
            self.hooks.on_log("Upload finished. Clicking Publish or Save.")
            return self._publish()
        except (Stopped, NeedsUser):
            raise
        except Exception as exc:
            if _is_closed_error(exc):
                raise
            video_id, href = self._safe_extract()
            if video_id:
                url = canonical_url(video_id, href)
                self.hooks.on_video_seen(video_id, url)
                return UploadResult(
                    kind="unverified",
                    video_id=video_id,
                    video_url=url,
                    message=f"Chrome lost the upload page. The file was not deleted. {exc}",
                )
            if submitted:
                return UploadResult(
                    kind="failed",
                    message=f"The upload did not finish. The file was not deleted. {exc}",
                )
            return UploadResult(
                kind="retryable",
                message=f"Could not start the upload. The file was not deleted. {exc}",
            )

    def _publish(self) -> UploadResult:
        button = self._first(DONE_SELECTORS, visible=True)
        if button is None or not self._enabled(button):
            return self._failed_after_submit("The Publish button was not available. The file was not deleted.")
        button.click(timeout=15000)
        return self._await_confirmation()

    def _await_confirmation(self) -> UploadResult:
        clicked_extra = False
        deadline = time.time() + self.confirm_timeout_s
        while time.time() < deadline:
            self._check_stop()
            if has_error_text(self._progress_text()):
                return self._failed_after_submit("YouTube reported an error after Publish. The file was not deleted.")
            self._remember_video_link()
            if not clicked_extra:
                clicked_extra = self._click_extra_publish()
            confirmed = self._confirmation_text()
            video_id, href = self._safe_extract()
            if confirmed and video_id and any(phrase in confirmed for phrase in SUCCESS_PHRASES):
                url = canonical_url(video_id, href)
                self.hooks.on_video_seen(video_id, url)
                return UploadResult(
                    kind="success",
                    video_id=video_id,
                    video_url=url,
                    message="YouTube confirmed the video was published or saved.",
                )
            time.sleep(self.poll_s)
        video_id, href = self._safe_extract()
        if video_id:
            url = canonical_url(video_id, href)
            self.hooks.on_video_seen(video_id, url)
            return UploadResult(
                kind="unverified",
                video_id=video_id,
                video_url=url,
                message=(
                    "The publish button was clicked, but YouTube did not confirm it. "
                    "The file was not deleted. Check YouTube Studio before uploading this file again."
                ),
            )
        return self._failed_after_submit("YouTube did not confirm the upload. The file was not deleted.")

    def _wait_until_publishable(self) -> str:
        deadline = time.time() + self.upload_timeout_s
        last_percent: int | None = None
        last_log = 0.0
        while time.time() < deadline:
            self._check_stop()
            text = self._progress_text()
            percent = parse_percent(text)
            detail = " ".join((text or "").split()) or "Waiting for YouTube"
            self.hooks.on_progress(percent if percent is not None else -1, detail)
            if percent != last_percent:
                last_percent = percent
            stage = "processing" if transfer_done(text) else "uploading"
            self.hooks.on_stage(stage)
            self._remember_video_link()
            if has_error_text(text):
                return "error"
            button = self._first(DONE_SELECTORS, visible=True)
            if transfer_done(text) and button is not None and self._enabled(button):
                return "ready"
            if button is not None and self._enabled(button) and not still_uploading(text):
                if self._enabled_since is None:
                    self._enabled_since = time.time()
                elif time.time() - self._enabled_since >= 10:
                    self.hooks.on_log(
                        "The progress label was missing. The publish button stayed available, so the app continued."
                    )
                    return "ready"
            else:
                self._enabled_since = None
            now = time.time()
            if now - last_log >= 60:
                self.hooks.on_log(f"Still working. YouTube says: {detail}")
                last_log = now
            time.sleep(self.poll_s)
        return "timeout"

    def _advance_to_visibility(self) -> bool:
        for _ in range(6):
            self._check_stop()
            if self._visibility_visible():
                return True
            self._ensure_kids()
            button = self._first(NEXT_SELECTORS, visible=True)
            if button is not None and self._wait_enabled(button, timeout=8):
                button.click(timeout=10000)
                time.sleep(min(self.poll_s, 0.3))
                continue
            if self._visibility_visible():
                return True
            self._ask_user(
                "YouTube is showing a question this app could not answer. "
                "Answer it in the Chrome window, then click Resume."
            )
        return self._visibility_visible()

    def _ensure_kids(self) -> None:
        selectors = KIDS_YES if self.made_for_kids else KIDS_NO
        if self._any_checked(selectors):
            return
        if self._click_any(selectors):
            return
        label = "Yes, it's made for kids" if self.made_for_kids else "No, it's not made for kids"
        if self._click_text(label):
            return
        self._ask_user(
            "Choose whether this video is made for kids in the Chrome window, then click Resume."
        )

    def _select_visibility(self, visibility: str) -> bool:
        choice = visibility if visibility in VISIBILITY_SELECTORS else "private"
        if choice != visibility:
            self.hooks.on_log("Unknown publishing option. Using Private.")
        if self._click_any(VISIBILITY_SELECTORS[choice]):
            return True
        if self._click_text(VISIBILITY_LABELS[choice]):
            return True
        self._ask_user(
            "Choose Private, Unlisted, or Public in the Chrome window, then click Resume."
        )
        return self._visibility_visible()

    def _ensure_file_input(self):
        for _ in range(3):
            found = self._open_dialog_once()
            if found is not None:
                return found
            kind = page_kind(self.page)
            if kind != "ready":
                self._ask_user(READY_MESSAGES.get(kind, READY_MESSAGES["unknown"]))
                continue
            break
        return None

    def _open_dialog_once(self):
        found = self._file_input()
        if found is not None:
            return found
        self._click_any(CREATE_SELECTORS)
        time.sleep(min(self.poll_s, 0.3))
        self._click_any(UPLOAD_MENU_SELECTORS)
        deadline = time.time() + 20
        while time.time() < deadline:
            self._check_stop()
            found = self._file_input()
            if found is not None:
                return found
            time.sleep(min(self.poll_s, 0.2))
        return None

    def _file_input(self):
        dialog_open = self._dialog_open()
        for selector in FILE_INPUT_SELECTORS:
            try:
                locator = self.page.locator(selector)
                if locator.count() == 0:
                    continue
                item = locator.first
                visible = False
                try:
                    visible = item.is_visible()
                except Exception:
                    visible = False
                if dialog_open or visible:
                    return item
            except Exception:
                continue
        return None

    def _dialog_open(self) -> bool:
        for selector in DIALOG_SELECTORS:
            try:
                locator = self.page.locator(selector)
                if locator.count() and locator.first.is_visible():
                    return True
            except Exception:
                continue
        return False

    def _visibility_visible(self) -> bool:
        for selector in VISIBILITY_SELECTORS["private"]:
            try:
                locator = self.page.locator(selector)
                if locator.count() and locator.first.is_visible():
                    return True
            except Exception:
                continue
        return False

    def _confirmation_text(self) -> str:
        chunks: list[str] = []
        for selector in POST_PUBLISH_SELECTORS:
            try:
                locator = self.page.locator(selector)
            except Exception:
                continue
            count = min(locator.count(), 3)
            for index in range(count):
                item = locator.nth(index)
                try:
                    if not item.is_visible():
                        continue
                    chunks.append(item.inner_text(timeout=1000))
                except Exception:
                    continue
        return "\n".join(chunks).lower().replace("\u2019", "'")

    def _click_extra_publish(self) -> bool:
        try:
            dialog = self.page.locator("ytcp-uploads-still-processing-dialog")
            if dialog.count() == 0 or not dialog.first.is_visible():
                return False
            button = dialog.first.locator("button, ytcp-button").filter(
                has_text=re.compile(r"publish|save", re.I)
            )
            if button.count() and self._enabled(button.first):
                button.first.click(timeout=10000)
                self.hooks.on_log("YouTube asked to publish while processing. Confirming that.")
                return True
        except Exception:
            return False
        return False

    def _progress_text(self) -> str:
        for selector in ("#progress-label", "ytcp-video-upload-progress", ".progress-label", "#upload-dialog", "ytcp-uploads-dialog"):
            try:
                locator = self.page.locator(selector)
                if locator.count() == 0:
                    continue
                text = locator.first.inner_text(timeout=1000)
                if text and text.strip():
                    return text
            except Exception:
                continue
        return ""

    def _remember_video_link(self) -> None:
        video_id, href = self._safe_extract()
        if video_id:
            self.hooks.on_video_seen(video_id, canonical_url(video_id, href))

    def _safe_extract(self) -> tuple[str, str]:
        hrefs: list[str] = []
        try:
            hrefs = self.page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)")
        except Exception:
            hrefs = []
        for href in hrefs or []:
            match = _VIDEO_URL.search(href or "")
            if match:
                return match.group(1), href
        try:
            text = self.page.inner_text("body", timeout=1000)
        except Exception:
            text = ""
        match = _VIDEO_URL.search(text or "")
        if match:
            return match.group(1), ""
        return "", ""

    def _replace_text(self, locator: object, text: str) -> None:
        try:
            locator.click(timeout=10000)  # type: ignore[attr-defined]
            locator.fill(text)  # type: ignore[attr-defined]
        except Exception:
            self._type_over(text)
            return
        try:
            current = locator.inner_text(timeout=2000)  # type: ignore[attr-defined]
        except Exception:
            current = ""
        expected = " ".join(text.split())
        actual = " ".join((current or "").split())
        if expected and expected not in actual:
            self._type_over(text)

    def _type_over(self, text: str) -> None:
        self.page.keyboard.press("Control+A")
        self.page.keyboard.press("Backspace")
        self.page.keyboard.insert_text(text)

    def _wait_visible(self, selectors: tuple[str, ...] | list[str], timeout: float):
        deadline = time.time() + timeout
        while time.time() < deadline:
            self._check_stop()
            found = self._first_visible(selectors)
            if found is not None:
                return found
            time.sleep(min(self.poll_s, 0.2))
        return None

    def _wait_enabled(self, locator: object, timeout: float) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            self._check_stop()
            if self._enabled(locator):
                return True
            time.sleep(min(self.poll_s, 0.2))
        return False

    def _first_visible(self, selectors: tuple[str, ...] | list[str]):
        return self._first(selectors, visible=True)

    def _first(self, selectors: tuple[str, ...] | list[str], visible: bool):
        for selector in selectors:
            try:
                locator = self.page.locator(selector)
                count = locator.count()
            except Exception:
                continue
            for index in range(min(count, 5)):
                item = locator.nth(index)
                if not visible:
                    return item
                try:
                    if item.is_visible():
                        return item
                except Exception:
                    continue
        return None

    def _click_any(self, selectors: tuple[str, ...] | list[str]) -> bool:
        target = self._first(selectors, visible=True)
        if target is None:
            return False
        try:
            target.click(timeout=10000)
            return True
        except Exception:
            return False

    def _click_text(self, label: str) -> bool:
        try:
            dialog = None
            for selector in DIALOG_SELECTORS:
                locator = self.page.locator(selector)
                if locator.count() and locator.first.is_visible():
                    dialog = locator.first
                    break
            scope = dialog if dialog is not None else self.page
            target = scope.get_by_text(label, exact=True)
            if target.count() and target.first.is_visible():
                target.first.click(timeout=10000)
                return True
        except Exception:
            return False
        return False

    def _any_checked(self, selectors: tuple[str, ...]) -> bool:
        for selector in selectors:
            try:
                locator = self.page.locator(selector)
                if locator.count() and self._checked(locator.first):
                    return True
            except Exception:
                continue
        return False

    def _checked(self, locator: object) -> bool:
        try:
            if locator.is_checked():  # type: ignore[attr-defined]
                return True
        except Exception:
            pass
        try:
            return locator.get_attribute("aria-checked") == "true"  # type: ignore[attr-defined]
        except Exception:
            return False

    def _enabled(self, locator: object) -> bool:
        try:
            item = locator.first if hasattr(locator, "first") and locator.first is not locator else locator  # type: ignore[attr-defined]
        except Exception:
            item = locator
        try:
            if hasattr(item, "is_visible") and not item.is_visible():
                return False
        except Exception:
            return False
        try:
            aria = item.get_attribute("aria-disabled")
            if aria and aria.lower() == "true":
                return False
            if item.get_attribute("disabled") is not None:
                return False
        except Exception:
            return False
        try:
            return bool(item.is_enabled())
        except Exception:
            return False

    def _ask_user(self, message: str) -> None:
        self.hooks.on_need_user(message)
        if not self.hooks.interactive:
            raise NeedsUser(message)
        self.hooks.control.pause()
        if not self.hooks.control.wait_if_paused():
            raise Stopped()

    def _check_stop(self) -> None:
        if not self.hooks.control.wait_if_paused():
            raise Stopped()

    def _failed_after_submit(self, message: str) -> UploadResult:
        video_id, href = self._safe_extract()
        if video_id:
            url = canonical_url(video_id, href)
            self.hooks.on_video_seen(video_id, url)
            return UploadResult(kind="unverified", video_id=video_id, video_url=url, message=message)
        return UploadResult(kind="failed", message=message)

    def _unfinished(self, submitted: bool, message: str) -> UploadResult:
        if submitted:
            return self._failed_after_submit(message)
        return UploadResult(kind="retryable", message=message)
