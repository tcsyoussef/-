"""Drive the real upload code against a local page that behaves like Studio.

This does not sign in to YouTube and does not upload a video to a channel.
"""

from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from youtube_uploader.browser import ChromeBrowser
from youtube_uploader.control import RunControl
from youtube_uploader.models import UploadRequest
from youtube_uploader.studio import StudioAutomator, UploadHooks, page_kind

FIXTURE = Path(__file__).parent / "fixtures" / "studio_home.html"


class _Hooks:
    def __init__(self) -> None:
        self.messages: list[str] = []
        self.control = RunControl()

    def log(self, message: str) -> None:
        self.messages.append(message)

    def progress(self, percent: int, detail: str) -> None:
        return None

    def stage(self, status: str) -> None:
        return None

    def video(self, video_id: str, url: str) -> None:
        return None

    def need_user(self, message: str) -> None:
        self.messages.append(message)

    def as_hooks(self) -> UploadHooks:
        return UploadHooks(
            control=self.control,
            on_log=self.log,
            on_progress=self.progress,
            on_stage=self.stage,
            on_video_seen=self.video,
            on_need_user=self.need_user,
            interactive=False,
        )


def _request(folder: Path, name: str = "Holiday.mp4") -> UploadRequest:
    path = folder / name
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
    return UploadRequest(
        file_path=path,
        folder=folder,
        title="Holiday special",
        description="A description for Holiday",
        visibility="private",
        made_for_kids=False,
    )


@pytest.fixture
def page():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        tab = browser.new_page()
        yield tab
        browser.close()


def test_classifier_sees_login_and_studio(page):
    page.set_content("<html><body><h1>Sign in</h1><p>Use your Google Account</p></body></html>")
    assert page_kind(page) == "login"
    page.set_content("<html><body><p>Verify it's you</p><p>unusual traffic from this browser</p></body></html>")
    assert page_kind(page) == "needs_user"
    page.goto(FIXTURE.resolve().as_uri())
    assert page_kind(page) == "ready"


def test_upload_flow_confirms_private_save(page, tmp_path):
    page.goto(FIXTURE.resolve().as_uri())
    hooks = _Hooks()
    result = StudioAutomator(page, hooks.as_hooks(), poll_s=0.1, upload_timeout_s=15, confirm_timeout_s=10).complete_upload(
        _request(tmp_path)
    )
    assert result.kind == "success", result.message
    assert result.video_id == "abcdefghijk"
    assert result.video_id in result.video_url
    filled = page.evaluate("() => window.__result")
    assert filled["title"] == "Holiday special"
    assert filled["description"] == "A description for Holiday"
    assert filled["visibility"] == "private"
    assert filled["kids"] == "no"


def test_failed_upload_is_not_success(page, tmp_path):
    page.goto(FIXTURE.resolve().as_uri() + "?mode=fail")
    hooks = _Hooks()
    result = StudioAutomator(page, hooks.as_hooks(), poll_s=0.1, upload_timeout_s=15, confirm_timeout_s=5).complete_upload(
        _request(tmp_path, "Broken.mp4")
    )
    assert result.kind in {"failed", "unverified"}
    assert result.kind != "success"


def test_missing_confirmation_is_not_success(page, tmp_path):
    page.goto(FIXTURE.resolve().as_uri() + "?mode=unverified")
    hooks = _Hooks()
    result = StudioAutomator(
        page,
        hooks.as_hooks(),
        poll_s=0.1,
        upload_timeout_s=15,
        confirm_timeout_s=2,
    ).complete_upload(_request(tmp_path, "Unverified.mp4"))
    assert result.kind == "unverified", result
    assert result.video_id == "abcdefghijk"


def test_persistent_context_runs_the_same_flow(tmp_path):
    fixture = FIXTURE.resolve().as_uri()
    browser = ChromeBrowser(
        profile_dir=tmp_path / "profile",
        channel=None,
        headless=True,
        studio_url=fixture,
        upload_url=fixture,
        poll_s=0.1,
    )
    hooks = _Hooks()
    try:
        result = browser.upload(_request(tmp_path, "Persistent.mp4"), hooks.as_hooks())
    finally:
        browser.close()
    assert result.kind == "success", result.message
    assert result.video_id == "abcdefghijk"
