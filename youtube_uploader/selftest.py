"""Checks that run inside the packaged app and during development.

These checks do not sign in to YouTube and do not upload a real video.
"""

from __future__ import annotations

import os
import tempfile
import threading
import time
from pathlib import Path

from youtube_uploader.constants import DEFAULT_FOLDER_WINDOWS
from youtube_uploader.context import AppContext
from youtube_uploader.control import RunControl
from youtube_uploader.database import Database
from youtube_uploader.hashing import sha256_file
from youtube_uploader.logging_setup import close_file_logs, configure
from youtube_uploader.models import Settings, UploadResult
from youtube_uploader.orchestrator import Orchestrator
from youtube_uploader.queue_view import build_queue, count_detected, count_remaining
from youtube_uploader.safety import evaluate_deletion, is_video_file, move_to_trash, verify_publish_result
from youtube_uploader.scanner import scan_folder
from youtube_uploader.settings_store import SettingsStore, default_settings
from youtube_uploader.studio import classify_page
from youtube_uploader.templates import render_description, render_title


class _Callbacks:
    def __init__(self) -> None:
        self.logs: list[str] = []
        self.banners: list[str] = []

    def log(self, message: str) -> None:
        self.logs.append(message)

    def banner(self, message: str) -> None:
        self.banners.append(message)

    def stage(self, filename: str, status: str) -> None:
        return None

    def progress(self, percent: int, detail: str) -> None:
        return None

    def queue_changed(self) -> None:
        return None

    def need_user(self, message: str) -> None:
        self.banners.append(message)


class _Browser:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls: list[object] = []

    def upload(self, request, hooks):
        self.calls.append(request)
        return self.handler(request, hooks)


def _video(folder: Path, name: str, payload: bytes) -> Path:
    path = folder / name
    path.write_bytes(payload)
    return path


def _settings(folder: Path, **changes) -> Settings:
    settings = Settings(folder=str(folder), title_template="{filename}", description_template="About {filename}")
    for key, value in changes.items():
        setattr(settings, key, value)
    return settings


def _orchestrator(folder: Path, db: Database, browser: _Browser, settings: Settings) -> tuple[Orchestrator, _Callbacks]:
    callbacks = _Callbacks()
    orchestrator = Orchestrator(db, lambda: settings, browser, RunControl(), callbacks)
    return orchestrator, callbacks


def _success(request, hooks) -> UploadResult:
    return UploadResult(
        kind="success",
        video_id="abcdefghijk",
        video_url="https://youtu.be/abcdefghijk",
        message="Video published",
    )


def check_templates() -> None:
    title, cut = render_title("Episode {filename}", "Clip 01.mp4")
    assert title == "Episode Clip 01" and cut is False
    same, _ = render_title("Same title", "ignored.mkv")
    assert same == "Same title"
    fallback, _ = render_title("   ", "My Movie.mp4")
    assert fallback == "My Movie"
    long_title, truncated = render_title("X" * 140, "A.mp4")
    assert truncated and len(long_title) <= 100
    description, desc_cut = render_description("Line\n{filename}\n", "A.mp4")
    assert description == "Line\nA\n" and desc_cut is False
    empty, _ = render_description("", "A.mp4")
    assert empty == ""


def check_scanner(tmp: Path | None = None) -> None:
    root = Path(tempfile.mkdtemp(dir=tmp))
    outside = Path(tempfile.mkdtemp(dir=tmp))
    _video(root, "b.mp4", b"b")
    _video(root, "a10.mp4", b"a10")
    _video(root, "a2.mp4", b"a2")
    (root / "notes.txt").write_text("no", encoding="utf-8")
    nested = root / "nested"
    nested.mkdir()
    _video(nested, "hidden.mp4", b"nested")
    external = _video(outside, "external.mp4", b"external")
    link = root / "linked.mp4"
    link.symlink_to(external)
    names = [item.path.name for item in scan_folder(root)]
    assert names == ["a2.mp4", "a10.mp4", "b.mp4"], names
    assert scan_folder(root / "missing") == []


def check_safety_matrix(tmp: Path | None = None) -> None:
    root = Path(tempfile.mkdtemp(dir=tmp))
    outside = Path(tempfile.mkdtemp(dir=tmp))
    path = _video(root, "clip.mp4", b"video-bytes")
    digest = sha256_file(path)
    db = Database(root / "library.db")
    record = db.ensure_record(path, digest)
    db.mark_published(
        record.id,
        title="Clip",
        sha256=digest,
        video_id="abcdefghijk",
        video_url="https://youtu.be/abcdefghijk",
        delete_after=True,
    )
    stored = db.get(record.id)
    assert stored is not None
    allowed = evaluate_deletion(auto_delete=True, record=stored, folder=root, expected_sha256=digest)
    assert allowed.allowed, allowed.reason
    off = evaluate_deletion(auto_delete=False, record=stored, folder=root, expected_sha256=digest)
    assert not off.allowed
    bad_hash = evaluate_deletion(auto_delete=True, record=stored, folder=root, expected_sha256="0" * 64)
    assert not bad_hash.allowed
    outside_file = _video(outside, "other.mp4", b"video-bytes")
    assert not is_video_file(outside_file, root)
    ok, reason = verify_publish_result("success", "abcdefghijk", "https://youtu.be/abcdefghijk")
    assert ok, reason
    bad, _ = verify_publish_result("success", "short", "https://youtu.be/short")
    assert not bad
    mismatch, _ = verify_publish_result("success", "abcdefghijk", "https://example.com/abcdefghijk")
    assert not mismatch
    text = root / "clip.txt"
    text.write_text("no", encoding="utf-8")
    assert not is_video_file(text, root)
    move_to_trash(path)
    assert not path.exists()
    db.close()


def check_recovery_keeps_file(tmp: Path | None = None) -> None:
    root = Path(tempfile.mkdtemp(dir=tmp))
    path = _video(root, "movie.mp4", b"movie")
    db = Database(root / "library.db")
    record = db.ensure_record(path, sha256_file(path))
    db.mark_uploading(record.id, record.sha256 or "", "Movie")
    db.set_link(record.id, "abcdefghijk", "https://youtu.be/abcdefghijk")
    names = db.fail_interrupted()
    assert names == ["movie.mp4"]
    stored = db.get(record.id)
    assert stored is not None
    assert stored.status == "failed"
    assert stored.youtube_video_id == "abcdefghijk"
    assert path.exists()
    assert db.fail_interrupted() == []
    db.close()


def check_upload_outcomes(tmp: Path | None = None) -> None:
    root = Path(tempfile.mkdtemp(dir=tmp))
    path = _video(root, "clip.mp4", b"payload-one")
    db = Database(root / "library.db")
    browser = _Browser(_success)
    settings = _settings(root, auto_delete=True, auto_sequence=False)
    orchestrator, _callbacks = _orchestrator(root, db, browser, settings)
    assert orchestrator.upload_one(path, root) == "published"
    assert not path.exists()
    stored = db.find_by_path(root / "clip.mp4")
    # The path is gone, so look up the published row by hash instead.
    published = db.find_published_by_hash(sha256_file_bytes(b"payload-one"))
    assert published is not None
    assert published.youtube_url == "https://youtu.be/abcdefghijk"
    assert published.deleted_at
    assert len(browser.calls) == 1

    kept = _video(root, "keep.mp4", b"payload-keep")
    settings.auto_delete = False
    assert orchestrator.upload_one(kept, root) == "published"
    assert kept.exists()
    assert len(browser.calls) == 2
    assert orchestrator.upload_one(kept, root) == "skipped"
    assert len(browser.calls) == 2
    assert kept.exists()

    failed = _video(root, "bad.mp4", b"payload-bad")

    def fail(request, hooks):
        return UploadResult(kind="failed", message="YouTube reported that the upload failed. The file was not deleted.")

    browser.handler = fail
    assert orchestrator.upload_one(failed, root) == "failed"
    assert failed.exists()
    failed_row = db.find_by_path(failed)
    assert failed_row is not None and failed_row.status == "failed"

    unverified = _video(root, "maybe.mp4", b"payload-maybe")

    def unsure(request, hooks):
        hooks.on_video_seen("abcdefghijk", "https://youtu.be/abcdefghijk")
        return UploadResult(
            kind="unverified",
            video_id="abcdefghijk",
            video_url="https://youtu.be/abcdefghijk",
            message="YouTube did not confirm the upload. The file was not deleted.",
        )

    browser.handler = unsure
    assert orchestrator.upload_one(unverified, root) == "failed"
    assert unverified.exists()
    assert orchestrator.upload_one(unverified, root) == "skipped"
    assert len([call for call in browser.calls if call.file_path.name == "maybe.mp4"]) == 1

    changed = _video(root, "changed.mp4", b"original-bytes")

    def rewrite(request, hooks):
        request.file_path.write_bytes(b"rewritten-bytes")
        return _success(request, hooks)

    browser.handler = rewrite
    settings.auto_delete = True
    assert orchestrator.upload_one(changed, root) == "published"
    assert changed.exists()
    assert changed.read_bytes() == b"rewritten-bytes"
    changed_row = db.find_by_path(changed)
    assert changed_row is not None
    assert "not removed" in (changed_row.error or "")

    outside = Path(tempfile.mkdtemp(dir=tmp))
    stray = _video(outside, "stray.mp4", b"stray")
    before = len(browser.calls)
    assert orchestrator.upload_one(stray, root) == "failed"
    assert len(browser.calls) == before
    assert stray.exists()
    db.close()


def check_chrome_crash_does_not_retry(tmp: Path | None = None) -> None:
    from youtube_uploader.browser import ChromeClosed

    root = Path(tempfile.mkdtemp(dir=tmp))
    path = _video(root, "crash.mp4", b"crash")
    db = Database(root / "library.db")

    def crash(request, hooks):
        hooks.on_video_seen("abcdefghijk", "https://youtu.be/abcdefghijk")
        raise ChromeClosed("window closed")

    browser = _Browser(crash)
    orchestrator, _callbacks = _orchestrator(root, db, browser, _settings(root, auto_delete=True))
    assert orchestrator.run(force_one=False) == "chrome"
    assert path.exists()
    assert len(browser.calls) == 1
    assert orchestrator.run(force_one=False) == "idle"
    assert len(browser.calls) == 1
    db.close()


def check_queue_and_sequence(tmp: Path | None = None) -> None:
    root = Path(tempfile.mkdtemp(dir=tmp))
    _video(root, "one.mp4", b"one")
    _video(root, "two.mp4", b"two")
    db = Database(root / "library.db")
    browser = _Browser(_success)
    settings = _settings(root, auto_delete=False, auto_sequence=True)
    orchestrator, _callbacks = _orchestrator(root, db, browser, settings)
    assert orchestrator.run(force_one=True) == "idle"
    assert len(browser.calls) == 1
    assert orchestrator.run(force_one=False) == "idle"
    assert len(browser.calls) == 2
    items = build_queue(root, db)
    assert count_detected(items) == 2
    assert count_remaining(items) == 0
    assert db.count_published() == 2
    db.close()


def check_settings_roundtrip(tmp: Path | None = None) -> None:
    root = Path(tempfile.mkdtemp(dir=tmp))
    store = SettingsStore(root / "settings.json")
    original = default_settings()
    if os.name == "nt":
        assert original.folder == DEFAULT_FOLDER_WINDOWS
    else:
        assert original.folder == ""
    assert DEFAULT_FOLDER_WINDOWS == r"D:\movie\1\appaut"
    saved = Settings(
        folder=r"D:\movie\1\appaut",
        title_template="Show {filename}",
        description_template="Desc {filename}",
        auto_sequence=True,
        auto_delete=False,
        visibility="unlisted",
        made_for_kids=False,
    )
    store.save(saved)
    loaded = store.load()
    assert loaded.title_template == "Show {filename}"
    assert loaded.description_template == "Desc {filename}"
    assert loaded.auto_sequence is True
    assert loaded.auto_delete is False
    assert loaded.visibility == "unlisted"
    assert loaded.folder == r"D:\movie\1\appaut"
    (root / "settings.json").write_text("{", encoding="utf-8")
    assert store.load().title_template == default_settings().title_template


def check_playwright_driver() -> None:
    import sys

    import playwright

    driver = Path(playwright.__file__).resolve().parent / "driver"
    node_name = "node.exe" if sys.platform == "win32" else "node"
    node = driver / node_name
    package = driver / "package" / "cli.js"
    assert node.exists(), f"Playwright driver is missing: {node}"
    assert package.exists(), f"Playwright driver package is missing: {package}"


def check_page_classifier() -> None:
    assert classify_page("https://studio.youtube.com/", "YouTube Studio", True) == "ready"
    assert classify_page("https://accounts.google.com/signin", "Sign in", False) == "login"
    assert classify_page("https://studio.youtube.com/", "Sign in to YouTube", False) == "login"
    assert classify_page("https://accounts.google.com/", "Verify it's you. Unusual traffic.", False) == "needs_user"
    assert classify_page("https://example.com/", "Nothing here", False) == "unknown"


def check_pause_and_stop() -> None:
    control = RunControl()
    control.pause()
    started = time.time()
    threading.Timer(0.25, control.resume).start()
    assert control.wait_if_paused() is True
    assert time.time() - started >= 0.2
    control.pause()
    threading.Timer(0.2, control.stop).start()
    assert control.wait_if_paused() is False


def check_gui(tmp: Path | None = None) -> None:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from youtube_uploader.gui.main_window import MainWindow

    _ = QApplication.instance() or QApplication([])
    root = Path(tempfile.mkdtemp(dir=tmp))
    _video(root, "Queue Clip.mp4", b"queue")
    configure(root / "uploader.log")
    ctx = AppContext(
        store=SettingsStore(root / "settings.json"),
        db=Database(root / "library.db"),
        log=__import__("logging").getLogger("yta"),
        profile_dir=root / "chrome-profile",
    )
    window = MainWindow(ctx)
    try:
        window.folder_edit.setText(str(root))
        window.title_edit.setText("Episode {filename}")
        window.description_edit.setPlainText("About {filename}")
        window.save_settings()
        window.refresh_queue()
        assert window.table.rowCount() == 1
        assert window.table.item(0, 0).text() == "Queue Clip.mp4"
        assert window.table.item(0, 2).text() == "Waiting"
        assert window.detected_value.text() == "1"
        assert window.remaining_value.text() == "1"
        window.close()
    finally:
        if window.worker.isRunning():
            window.worker.shutdown()
            window.worker.wait(8000)
    reloaded = MainWindow(ctx)
    try:
        assert reloaded.title_edit.text() == "Episode {filename}"
        assert reloaded.description_edit.toPlainText() == "About {filename}"
        assert reloaded.folder_edit.text() == str(root)
        reloaded.close()
    finally:
        if reloaded.worker.isRunning():
            reloaded.worker.shutdown()
            reloaded.worker.wait(8000)
    ctx.db.close()
    close_file_logs()


def sha256_file_bytes(payload: bytes) -> str:
    import hashlib

    return hashlib.sha256(payload).hexdigest()


CHECKS = (
    ("templates", check_templates),
    ("scanner", check_scanner),
    ("deletion safety", check_safety_matrix),
    ("restart recovery", check_recovery_keeps_file),
    ("upload outcomes", check_upload_outcomes),
    ("chrome crash", check_chrome_crash_does_not_retry),
    ("queue and sequence", check_queue_and_sequence),
    ("settings", check_settings_roundtrip),
    ("playwright driver", check_playwright_driver),
    ("page classifier", check_page_classifier),
    ("pause and stop", check_pause_and_stop),
    ("window", check_gui),
)


def run() -> tuple[int, str]:
    lines: list[str] = []
    failed = 0
    with tempfile.TemporaryDirectory(prefix="yta-selftest-") as temporary:
        try:
            for name, function in CHECKS:
                try:
                    if function in {
                        check_scanner,
                        check_safety_matrix,
                        check_recovery_keeps_file,
                        check_upload_outcomes,
                        check_chrome_crash_does_not_retry,
                        check_queue_and_sequence,
                        check_settings_roundtrip,
                        check_gui,
                    }:
                        function(Path(temporary))
                    else:
                        function()
                    lines.append(f"PASS {name}")
                except Exception as exc:
                    failed += 1
                    lines.append(f"FAIL {name}: {type(exc).__name__}: {exc}")
        finally:
            close_file_logs()
    lines.append(f"{len(CHECKS) - failed} passed, {failed} failed")
    return (1 if failed else 0), "\n".join(lines) + "\n"
