"""Title and description templates. ``{filename}`` is the name without the extension."""

from __future__ import annotations

from pathlib import Path

from youtube_uploader.constants import DESCRIPTION_LIMIT, TITLE_LIMIT


def filename_stem(filename: str) -> str:
    return Path(filename).stem


def render_title(template: str | None, filename: str) -> tuple[str, bool]:
    stem = filename_stem(filename)
    raw = template.strip() if template and template.strip() else "{filename}"
    text = raw.replace("{filename}", stem).strip() or stem
    truncated = len(text) > TITLE_LIMIT
    if truncated:
        text = text[:TITLE_LIMIT].rstrip()
    return text, truncated


def render_description(template: str | None, filename: str) -> tuple[str, bool]:
    stem = filename_stem(filename)
    text = (template or "").replace("{filename}", stem)
    truncated = len(text) > DESCRIPTION_LIMIT
    if truncated:
        text = text[:DESCRIPTION_LIMIT]
    return text, truncated
