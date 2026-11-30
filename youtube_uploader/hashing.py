"""Chunked file hashing that can be paused or stopped."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

from youtube_uploader.control import RunControl


class Stopped(Exception):
    """The person stopped the run, or closed the app, before this step finished."""


def sha256_file(
    path: Path,
    control: RunControl | None = None,
    progress: Callable[[int], None] | None = None,
    chunk: int = 8 * 1024 * 1024,
) -> str:
    digest = hashlib.sha256()
    size = path.stat().st_size
    read = 0
    with path.open("rb") as handle:
        while True:
            if control is not None and not control.wait_if_paused():
                raise Stopped()
            block = handle.read(chunk)
            if not block:
                break
            digest.update(block)
            read += len(block)
            if progress is not None and size:
                progress(min(100, int(read * 100 / size)))
    if progress is not None:
        progress(100)
    return digest.hexdigest()
