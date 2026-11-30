"""Pause, resume, and stop flags shared by the upload worker."""

from __future__ import annotations

import threading


class RunControl:
    """Cooperative control for a long upload.

    ``wait_if_paused`` returns immediately while the run is active. It blocks
    while paused, and returns False once stop has been requested.
    """

    def __init__(self) -> None:
        self._resume = threading.Event()
        self._resume.set()
        self._stop = threading.Event()

    def pause(self) -> None:
        self._resume.clear()

    def resume(self) -> None:
        self._resume.set()

    def stop(self) -> None:
        self._stop.set()
        self._resume.set()

    def reset(self) -> None:
        self._stop.clear()
        self._resume.set()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    @property
    def paused(self) -> bool:
        return not self._resume.is_set()

    def wait_if_paused(self) -> bool:
        while not self._resume.is_set():
            if self._stop.is_set():
                return False
            self._resume.wait(0.2)
        return not self._stop.is_set()
