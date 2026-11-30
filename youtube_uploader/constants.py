"""Shared limits, statuses, and file types."""

from __future__ import annotations

APP_NAME = "YouTube Auto Uploader"
VERSION = "1.0.0"

DEFAULT_FOLDER_WINDOWS = r"D:\movie\1\appaut"

VIDEO_EXTENSIONS = {
    ".mp4",
    ".mov",
    ".mkv",
    ".avi",
    ".wmv",
    ".mpeg",
    ".mpg",
    ".mpeg4",
    ".flv",
    ".webm",
    ".m4v",
    ".3gp",
    ".3gpp",
    ".mts",
    ".m2ts",
    ".ogv",
}

TITLE_LIMIT = 100
DESCRIPTION_LIMIT = 5000

STATUS_WAITING = "waiting"
STATUS_UPLOADING = "uploading"
STATUS_PROCESSING = "processing"
STATUS_PUBLISHED = "published"
STATUS_FAILED = "failed"

STATUSES = (
    STATUS_WAITING,
    STATUS_UPLOADING,
    STATUS_PROCESSING,
    STATUS_PUBLISHED,
    STATUS_FAILED,
)

VISIBILITIES = ("private", "unlisted", "public")

STUDIO_HOME = "https://studio.youtube.com/"
UPLOAD_URL = "https://www.youtube.com/upload"

# Large movies can take hours. This is a ceiling, not a fixed delay.
UPLOAD_WAIT_SECONDS = 6 * 60 * 60
CONFIRM_WAIT_SECONDS = 90

VIDEO_ID_PATTERN = r"[A-Za-z0-9_-]{11}"
