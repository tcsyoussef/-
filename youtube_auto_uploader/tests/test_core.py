"""Unit tests for scanner, database, settings, and deletion safety."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import AppSettings, SettingsStore
from app.database import Database
from app.scanner import format_size, has_video_extension, is_video_file, scan_folder


class SettingsTests(unittest.TestCase):
    def test_template_filename(self) -> None:
        s = AppSettings(general_title="Upload: {filename}", general_description="File {filename}")
        self.assertEqual(s.apply_template(s.general_title, "my_video.mp4"), "Upload: my_video")
        self.assertEqual(s.apply_template(s.general_description, "clip.mkv"), "File clip")

    def test_persist(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "settings.json"
            store = SettingsStore(path)
            store.update(general_title="Hello {filename}", auto_delete=False)
            store2 = SettingsStore(path)
            self.assertEqual(store2.settings.general_title, "Hello {filename}")
            self.assertFalse(store2.settings.auto_delete)


class DatabaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.td = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.td.name) / "t.db")

    def tearDown(self) -> None:
        self.td.cleanup()

    def test_upsert_and_next(self) -> None:
        p = Path(self.td.name) / "a.mp4"
        p.write_bytes(b"abc")
        rec = self.db.upsert_waiting(p, 3, 1.0)
        self.assertEqual(rec.status, "Waiting")
        nxt = self.db.next_waiting()
        self.assertIsNotNone(nxt)
        assert nxt is not None
        self.assertEqual(nxt.filename, "a.mp4")

    def test_published_not_redone(self) -> None:
        p = Path(self.td.name) / "b.mp4"
        p.write_bytes(b"xyz")
        rec = self.db.upsert_waiting(p, 3, 1.0)
        self.db.set_status(rec.id, "Published", youtube_id="abcdefghijk", youtube_url="https://youtu.be/abcdefghijk")
        self.assertTrue(self.db.was_successfully_uploaded(str(p)))
        self.assertIsNone(self.db.next_waiting())

    def test_failed_preserves_file_status(self) -> None:
        p = Path(self.td.name) / "c.mp4"
        p.write_bytes(b"data")
        rec = self.db.upsert_waiting(p, 4, 1.0)
        self.db.set_status(rec.id, "Failed", error="network")
        self.assertTrue(p.exists())
        again = self.db.get_by_id(rec.id)
        assert again is not None
        self.assertEqual(again.status, "Failed")
        self.assertEqual(again.deleted_local, 0)


class ScannerTests(unittest.TestCase):
    def test_extensions(self) -> None:
        self.assertTrue(has_video_extension(Path("x.mp4")))
        self.assertTrue(has_video_extension(Path("x.MKV")))
        self.assertFalse(has_video_extension(Path("x.txt")))
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "real.mp4"
            p.write_bytes(b"x")
            self.assertTrue(is_video_file(p))
            self.assertFalse(is_video_file(Path(td) / "missing.mp4"))

    def test_format_size(self) -> None:
        self.assertEqual(format_size(500), "500 B")
        self.assertIn("KB", format_size(2048))

    def test_scan(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            (folder / "one.mp4").write_bytes(b"12345")
            (folder / "two.mov").write_bytes(b"1234567890")
            (folder / "note.txt").write_text("ignore")
            db = Database(folder / "db.sqlite")
            result = scan_folder(folder, db)
            self.assertEqual(result.total, 2)
            self.assertEqual(result.waiting, 2)
            names = {v.filename for v in result.videos}
            self.assertEqual(names, {"one.mp4", "two.mov"})


class DeletionSafetyTests(unittest.TestCase):
    """Mirror the worker's deletion guardrails without Qt/Playwright."""

    def test_refuse_without_youtube_id(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            video = folder / "clip.mp4"
            video.write_bytes(b"content")
            db = Database(folder / "db.sqlite")
            rec = db.upsert_waiting(video, video.stat().st_size, video.stat().st_mtime)
            # Simulate incomplete publish
            db.set_status(rec.id, "Published", youtube_id="")
            rec2 = db.get_by_id(rec.id)
            assert rec2 is not None
            # Guard: no youtube_id => must not delete
            should_delete = bool(rec2.youtube_id) and rec2.status == "Published"
            self.assertFalse(should_delete)
            self.assertTrue(video.exists())

    def test_delete_only_inside_folder_after_verify(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td) / "videos"
            folder.mkdir()
            video = folder / "ok.mp4"
            video.write_bytes(b"content")
            outside = Path(td) / "outside.mp4"
            outside.write_bytes(b"other")

            db = Database(Path(td) / "db.sqlite")
            rec = db.upsert_waiting(video, 7, 1.0)
            db.set_status(
                rec.id,
                "Published",
                youtube_id="ABCDEFGHIJK",
                youtube_url="https://youtu.be/ABCDEFGHIJK",
            )
            rec = db.get_by_id(rec.id)
            assert rec is not None

            resolved = Path(rec.filepath).resolve()
            root = folder.resolve()
            inside = root in resolved.parents or resolved.parent == root
            self.assertTrue(inside)
            # Outside file must not match
            self.assertFalse(root in outside.resolve().parents or outside.parent == root)

            if inside and rec.status == "Published" and rec.youtube_id:
                resolved.unlink()
                db.mark_deleted_local(rec.id)
            self.assertFalse(video.exists())
            self.assertTrue(outside.exists())


if __name__ == "__main__":
    unittest.main()
