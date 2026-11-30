"""Start the desktop application."""

from __future__ import annotations

import sys

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from youtube_uploader.constants import APP_NAME
from youtube_uploader.context import build_context
from youtube_uploader.gui.main_window import MainWindow
from youtube_uploader.gui.theme import app_icon
from youtube_uploader.paths import app_data_dir


def main() -> int:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("YouTubeAutoUploader.App")
    QApplication.setStyle("Fusion")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setWindowIcon(app_icon())
    ctx = build_context()
    ctx.log.info("%s started", APP_NAME)
    lock = QLockFile(str(app_data_dir() / "app.lock"))
    if not lock.tryLock(100):
        QMessageBox.warning(None, APP_NAME, "YouTube Auto Uploader is already open.")
        return 1
    window = MainWindow(ctx)
    window.setWindowIcon(app_icon())
    window.show()
    code = app.exec()
    ctx.db.close()
    return code
