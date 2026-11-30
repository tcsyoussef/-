"""Open the real YouTube Studio address and classify whatever Google returns.

This does not sign in and does not upload a video.
"""

from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from youtube_uploader.studio import page_kind


def test_youtube_studio_address_loads():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            response = page.goto("https://studio.youtube.com/", wait_until="domcontentloaded", timeout=60_000)
        finally:
            url = page.url
            kind = page_kind(page)
            browser.close()
    assert response is not None, "YouTube Studio did not return a response"
    host = (urlparse(url).hostname or "").lower()
    assert "google" in host or "youtube" in host, url
    assert kind in {"login", "needs_user", "ready", "unknown"}, kind
