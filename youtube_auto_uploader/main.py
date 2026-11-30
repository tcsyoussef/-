#!/usr/bin/env python3
"""YouTube Auto Uploader – entry point."""

from __future__ import annotations

import os
import sys
import traceback


def _prepare_environment() -> None:
    # Ensure local package imports work when frozen and when run from source
    root = os.path.dirname(os.path.abspath(__file__))
    if root not in sys.path:
        sys.path.insert(0, root)
    # High-DPI friendly
    os.environ.setdefault("QT_AUTO_SCREEN_SCALE_FACTOR", "1")


def main() -> int:
    _prepare_environment()
    try:
        from PySide6.QtWidgets import QApplication

        from app.logger import setup_logging
        from app.ui.main_window import MainWindow

        setup_logging()
        app = QApplication(sys.argv)
        app.setApplicationName("YouTube Auto Uploader")
        app.setOrganizationName("YouTubeAutoUploader")
        window = MainWindow()
        window.show()
        return app.exec()
    except Exception:
        # Last-resort error dialog for packaged EXE
        err = traceback.format_exc()
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox

            app = QApplication.instance() or QApplication(sys.argv)
            QMessageBox.critical(None, "YouTube Auto Uploader – Crash", err)
        except Exception:
            print(err, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
