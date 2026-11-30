"""Rules that decide whether a file may be removed from the video folder.

Removal is allowed only when every check passes. There is no permanent-delete
fallback. ``move_to_trash`` sends the file to the Recycle Bin.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from youtube_uploader.constants import STATUS_PUBLISHED, VIDEO_EXTENSIONS, VIDEO_ID_PATTERN
from youtube_uploader.models import VideoRecord
import re


_VIDEO_ID = re.compile(VIDEO_ID_PATTERN)


@dataclass(frozen=True)
class DeletionDecision:
    allowed: bool
    reason: str


def is_within_directory(file_path: Path, folder: Path) -> bool:
    try:
        folder_resolved = folder.resolve(strict=True)
        file_resolved = file_path.resolve(strict=True)
    except (OSError, RuntimeError):
        return False
    if not folder_resolved.is_dir():
        return False
    if file_resolved == folder_resolved:
        return False
    return file_resolved.is_relative_to(folder_resolved)


def is_video_file(path: Path, folder: Path) -> bool:
    if path.is_symlink():
        return False
    if not path.is_file():
        return False
    name = path.name
    if name.startswith(".") or name.startswith("~$"):
        return False
    if path.suffix.lower() not in VIDEO_EXTENSIONS:
        return False
    return is_within_directory(path, folder)


def verify_publish_result(kind: str, video_id: str, video_url: str) -> tuple[bool, str]:
    if kind != "success":
        return False, "YouTube did not confirm the upload. The file was not deleted."
    if not video_id or _VIDEO_ID.fullmatch(video_id) is None:
        return False, "YouTube did not confirm a video id. The file was not deleted."
    url = video_url or ""
    if not url.startswith("https://") or video_id not in url:
        return False, "The YouTube link did not match the video id. The file was not deleted."
    if "youtu.be/" not in url and "youtube.com/" not in url:
        return False, "The video link was not on YouTube. The file was not deleted."
    return True, ""


def evaluate_deletion(
    *,
    auto_delete: bool,
    record: VideoRecord | None,
    folder: Path,
    expected_sha256: str,
) -> DeletionDecision:
    if not auto_delete:
        return DeletionDecision(False, "Automatic removal is off. The file stays in the folder.")
    if record is None:
        return DeletionDecision(False, "There is no upload record for this file. It was not removed.")
    if record.status != STATUS_PUBLISHED:
        return DeletionDecision(False, "The video is not marked published. The file was not removed.")
    ok, reason = verify_publish_result("success", record.youtube_video_id or "", record.youtube_url or "")
    if not ok:
        return DeletionDecision(False, reason)
    if not record.sha256 or record.sha256 != expected_sha256:
        return DeletionDecision(False, "The file fingerprint does not match the uploaded video. It was not removed.")
    path = Path(record.file_path)
    if path.is_symlink():
        return DeletionDecision(False, "The path is a shortcut, so it was not removed.")
    if not path.is_file():
        return DeletionDecision(False, "The original file is no longer a file in the folder.")
    if path.suffix.lower() not in VIDEO_EXTENSIONS:
        return DeletionDecision(False, "Refused to remove a file that is not a video.")
    if not is_within_directory(path, folder):
        return DeletionDecision(False, "Refused to remove a file outside the selected folder.")
    try:
        if path.stat().st_size != record.file_size:
            return DeletionDecision(False, "The file size changed after upload. It was not removed.")
    except OSError as exc:
        return DeletionDecision(False, f"Could not check the file before removal. {exc}")
    return DeletionDecision(True, "YouTube confirmed this upload. The file can be moved to the Recycle Bin.")


def move_to_trash(path: Path) -> None:
    """Move one file to the Recycle Bin. Never deletes unrelated paths."""
    if path.is_symlink() or not path.is_file():
        raise OSError(f"Refusing to remove {path}")
    from send2trash import send2trash

    send2trash(str(path))
