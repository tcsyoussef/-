"""Entry point for the source checkout and the packaged Windows app."""

from __future__ import annotations

import multiprocessing
import sys
from pathlib import Path


def _write_report(report: str) -> None:
    targets = [Path.cwd() / "selftest-report.txt"]
    if getattr(sys, "frozen", False):
        targets.append(Path(sys.executable).resolve().parent / "selftest-report.txt")
    for target in targets:
        try:
            target.write_text(report, encoding="utf-8")
        except OSError:
            continue


def _emit(report: str) -> None:
    stream = sys.stdout
    if stream is None:
        return
    try:
        stream.write(report)
        if not report.endswith("\n"):
            stream.write("\n")
        stream.flush()
    except Exception:
        return


def main() -> int:
    multiprocessing.freeze_support()
    if "--self-test" in sys.argv:
        import os

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from youtube_uploader.selftest import run

        code, report = run()
        _write_report(report)
        _emit(report)
        return code
    from youtube_uploader.app import main as run_app

    return run_app()


if __name__ == "__main__":
    sys.exit(main())
