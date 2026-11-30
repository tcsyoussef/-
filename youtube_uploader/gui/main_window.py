"""Main window for YouTube Auto Uploader."""

from __future__ import annotations

import logging

from PySide6.QtCore import QFileSystemWatcher, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QCloseEvent, QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from youtube_uploader.constants import APP_NAME
from youtube_uploader.context import AppContext, build_context
from youtube_uploader.gui.theme import STATUS_COLORS, STYLESHEET, status_text
from youtube_uploader.models import Settings
from youtube_uploader.paths import app_data_dir
from youtube_uploader.queue_view import build_queue, count_detected, count_remaining
from youtube_uploader.util import format_local, human_size
from youtube_uploader.worker import Worker

COLUMNS = ("Filename", "Size", "Status", "Upload date", "YouTube link", "Error")


class QtLogHandler(logging.Handler):
    def __init__(self, emit_line) -> None:
        super().__init__()
        self._emit_line = emit_line

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._emit_line(self.format(record))
        except RuntimeError:
            pass


class MainWindow(QMainWindow):
    log_signal = Signal(str)

    def __init__(self, ctx: AppContext | None = None) -> None:
        super().__init__()
        self.ctx = ctx or build_context()
        self.settings = self.ctx.store.load()
        self._closing = False
        self._job_active = False
        self._paused = False
        self.worker = Worker(self.ctx, lambda: self.settings)
        self.watcher = QFileSystemWatcher(self)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(300)
        self._save_timer.timeout.connect(self.save_settings)
        self._build_ui()
        self._apply_settings(self.settings)
        self._connect()
        interrupted = self.ctx.db.fail_interrupted()
        if interrupted:
            names = ", ".join(interrupted)
            self.ctx.log.info("Recovered interrupted uploads: %s", names)
            self._set_banner(
                f"Recovered an interrupted upload for {names}. The video file was not deleted.",
                "warn",
            )
        self.refresh_queue()
        self._watch_folder()
        self.worker.start()
        self.worker.submit({"type": "recover"})
        self._set_idle_ui()

    def _build_ui(self) -> None:
        self.setWindowTitle(APP_NAME)
        self.setMinimumWidth(980)
        self.resize(self.settings.window_width, self.settings.window_height)
        self.setStyleSheet(STYLESHEET)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 12)
        layout.setSpacing(12)

        layout.addWidget(self._header())
        self.banner = QLabel()
        self.banner.setWordWrap(True)
        self.banner.hide()
        layout.addWidget(self.banner)
        layout.addLayout(self._stats_row())
        layout.addLayout(self._folder_row())

        layout.addWidget(self._settings_card(), 0)
        layout.addWidget(self._controls_card(), 0)
        layout.addWidget(self._queue_card(), 1)
        log = self._log_card()
        log.setFixedHeight(108)
        layout.addWidget(log, 0)
        layout.activate()
        hint = self.centralWidget().sizeHint()
        self.setMinimumHeight(hint.height() + self.menuBar().sizeHint().height() + 28)

        status = QStatusBar()
        self.setStatusBar(status)
        status.showMessage("Sign in once in Chrome. This app never asks for your Google password.")
        self._build_menu()

    def _header(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("header")
        row = QHBoxLayout(frame)
        text = QVBoxLayout()
        title = QLabel(APP_NAME)
        title.setObjectName("title")
        subtitle = QLabel("Uploads videos from one folder to your YouTube channel with Chrome.")
        subtitle.setObjectName("subtitle")
        text.addWidget(title)
        text.addWidget(subtitle)
        row.addLayout(text, 1)
        return frame

    def _stats_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        self.detected_value = self._add_stat(row, "Videos detected")
        self.uploaded_value = self._add_stat(row, "Uploaded successfully")
        self.remaining_value = self._add_stat(row, "Remaining")
        self.status_value = self._add_stat(row, "Upload status")
        self.status_value.setText("Idle")
        return row

    def _add_stat(self, row: QHBoxLayout, caption: str) -> QLabel:
        frame = QFrame()
        frame.setObjectName("card")
        column = QVBoxLayout(frame)
        label = QLabel(caption)
        label.setObjectName("muted")
        value = QLabel("0")
        value.setObjectName("statValue")
        column.addWidget(label)
        column.addWidget(value)
        row.addWidget(frame, 1)
        return value

    def _folder_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        label = QLabel("Folder")
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText(r"D:\movie\1\appaut")
        browse = QPushButton("Browse folder")
        browse.clicked.connect(self.browse_folder)
        rescan = QPushButton("Rescan")
        rescan.clicked.connect(self.refresh_queue)
        row.addWidget(label)
        row.addWidget(self.folder_edit, 1)
        row.addWidget(browse)
        row.addWidget(rescan)
        return row

    def _settings_card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("card")
        frame.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        layout = QVBoxLayout(frame)
        layout.setSpacing(8)
        title_label = QLabel("General Title")
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Example: My Movie - {filename}")
        self.title_edit.setMinimumHeight(36)
        description_label = QLabel("General Description")
        self.description_edit = QPlainTextEdit()
        self.description_edit.setPlaceholderText(
            "Used for every video. Include {filename} if you want the video name in the text."
        )
        self.description_edit.setFixedHeight(72)
        self.description_edit.document().setDocumentMargin(8)
        layout.addWidget(title_label)
        layout.addWidget(self.title_edit)
        layout.addWidget(description_label)
        layout.addWidget(self.description_edit)

        options = QGridLayout()
        options.setHorizontalSpacing(12)
        options.setVerticalSpacing(8)
        options.addWidget(QLabel("Publishing"), 0, 0)
        self.visibility = QComboBox()
        self.visibility.addItem("Private (recommended)", "private")
        self.visibility.addItem("Unlisted", "unlisted")
        self.visibility.addItem("Public", "public")
        self.visibility.setMinimumHeight(36)
        options.addWidget(self.visibility, 0, 1)
        options.addWidget(QLabel("Made for kids"), 0, 2)
        self.kids = QComboBox()
        self.kids.addItem("No, it's not made for kids", False)
        self.kids.addItem("Yes, it's made for kids", True)
        self.kids.setMinimumHeight(36)
        options.addWidget(self.kids, 0, 3)
        options.setColumnStretch(1, 1)
        options.setColumnStretch(3, 1)
        layout.addLayout(options)

        self.sequence_box = QCheckBox("Upload the next videos automatically")
        self.delete_box = QCheckBox("After YouTube confirms publish, move the file to the Recycle Bin")
        self.sequence_box.setMinimumHeight(24)
        self.delete_box.setMinimumHeight(24)
        layout.addWidget(self.sequence_box)
        layout.addWidget(self.delete_box)
        note = QLabel(
            "A file moves to the Recycle Bin only after YouTube confirms it, and only if that option is on. "
            "If the upload fails, Chrome closes, or YouTube does not confirm it, the file stays in the folder."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)
        return frame

    def _controls_card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("card")
        frame.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        layout = QVBoxLayout(frame)
        layout.setSpacing(8)
        self.current_label = QLabel("Current video: —")
        self.detail_label = QLabel("Idle")
        self.detail_label.setObjectName("muted")
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setFormat("%p%")
        self.progress.setTextVisible(True)
        layout.addWidget(self.current_label)
        layout.addWidget(self.progress)
        layout.addWidget(self.detail_label)

        primary = QHBoxLayout()
        secondary = QHBoxLayout()
        self.start_button = QPushButton("Start Upload")
        self.start_button.setObjectName("primary")
        self.pause_button = QPushButton("Pause")
        self.resume_button = QPushButton("Resume")
        self.stop_button = QPushButton("Stop")
        self.stop_button.setObjectName("stop")
        self.next_button = QPushButton("Upload Next Video")
        self.studio_button = QPushButton("Open YouTube Studio")
        self.reupload_button = QPushButton("Allow re-upload")
        for button in (self.start_button, self.pause_button, self.resume_button, self.stop_button):
            button.setMinimumHeight(36)
            primary.addWidget(button)
        primary.addStretch(1)
        for button in (self.next_button, self.studio_button, self.reupload_button):
            button.setMinimumHeight(36)
            secondary.addWidget(button)
        secondary.addStretch(1)
        layout.addLayout(primary)
        layout.addLayout(secondary)
        self.start_button.clicked.connect(lambda: self.start_upload(False))
        self.next_button.clicked.connect(lambda: self.start_upload(True))
        self.pause_button.clicked.connect(self.pause_upload)
        self.resume_button.clicked.connect(self.resume_upload)
        self.stop_button.clicked.connect(self.stop_upload)
        self.studio_button.clicked.connect(self.open_studio)
        self.reupload_button.clicked.connect(self.allow_reupload)
        return frame

    def _queue_card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("card")
        layout = QVBoxLayout(frame)
        label = QLabel("Video queue")
        layout.addWidget(label)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setWordWrap(False)
        self.table.setShowGrid(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        header.setSectionResizeMode(4, QHeaderView.Interactive)
        header.setSectionResizeMode(5, QHeaderView.Stretch)
        self.table.setColumnWidth(4, 230)
        self.table.setMinimumHeight(120)
        self.table.cellDoubleClicked.connect(self._open_link)
        layout.addWidget(self.table)
        return frame

    def _log_card(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("card")
        layout = QVBoxLayout(frame)
        layout.addWidget(QLabel("Log"))
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(400)
        self.log_view.document().setDocumentMargin(8)
        layout.addWidget(self.log_view)
        return frame

    def _build_menu(self) -> None:
        file_menu = self.menuBar().addMenu("File")
        choose = QAction("Choose folder", self)
        choose.triggered.connect(self.browse_folder)
        data = QAction("Open data folder", self)
        data.triggered.connect(self.open_data_folder)
        quit_action = QAction("Exit", self)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(choose)
        file_menu.addAction(data)
        file_menu.addSeparator()
        file_menu.addAction(quit_action)
        help_menu = self.menuBar().addMenu("Help")
        about = QAction("About", self)
        about.triggered.connect(self.show_about)
        help_menu.addAction(about)

    def _connect(self) -> None:
        self.title_edit.textChanged.connect(self._save_timer.start)
        self.description_edit.textChanged.connect(self._save_timer.start)
        self.folder_edit.editingFinished.connect(self._folder_edited)
        self.visibility.currentIndexChanged.connect(self.save_settings)
        self.kids.currentIndexChanged.connect(self.save_settings)
        self.sequence_box.toggled.connect(self.save_settings)
        self.delete_box.toggled.connect(self._delete_toggled)
        self.watcher.directoryChanged.connect(lambda _path: self.refresh_queue())
        self.log_signal.connect(self._append_log)
        self._log_handler = QtLogHandler(self.log_signal.emit)
        self._log_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        self.ctx.log.addHandler(self._log_handler)
        self.worker.banner.connect(lambda message, level: self._set_banner(message, level))
        self.worker.need_user.connect(self._on_need_user)
        self.worker.progress.connect(self._on_progress)
        self.worker.stage.connect(self._on_stage)
        self.worker.queue_changed.connect(self.refresh_queue)
        self.worker.idle.connect(self._on_idle)
        self.worker.failed.connect(self._on_failed)

    def _apply_settings(self, settings: Settings) -> None:
        widgets = (
            self.folder_edit,
            self.title_edit,
            self.description_edit,
            self.visibility,
            self.kids,
            self.sequence_box,
            self.delete_box,
        )
        for widget in widgets:
            widget.blockSignals(True)
        self.folder_edit.setText(settings.folder)
        self.title_edit.setText(settings.title_template)
        self.description_edit.setPlainText(settings.description_template)
        self._set_combo(self.visibility, settings.visibility)
        self._set_combo(self.kids, settings.made_for_kids)
        self.sequence_box.setChecked(settings.auto_sequence)
        self.delete_box.setChecked(settings.auto_delete)
        for widget in widgets:
            widget.blockSignals(False)
        if settings.window_x is not None and settings.window_y is not None:
            self.move(settings.window_x, settings.window_y)

    def save_settings(self) -> None:
        self.settings = Settings(
            folder=self.folder_edit.text().strip(),
            title_template=self.title_edit.text(),
            description_template=self.description_edit.toPlainText(),
            auto_sequence=self.sequence_box.isChecked(),
            auto_delete=self.delete_box.isChecked(),
            visibility=str(self.visibility.currentData()),
            made_for_kids=bool(self.kids.currentData()),
            max_retries=self.settings.max_retries,
            window_x=self.x(),
            window_y=self.y(),
            window_width=self.width(),
            window_height=self.height(),
        )
        self.ctx.store.save(self.settings)
        self._watch_folder()

    def _folder_edited(self) -> None:
        self.save_settings()
        self.refresh_queue()

    def _delete_toggled(self, checked: bool) -> None:
        if checked:
            answer = QMessageBox.question(
                self,
                "Move uploaded videos to the Recycle Bin",
                "After YouTube confirms a video was published or saved, that file is moved to the Recycle Bin.\n\n"
                "If the upload fails, Chrome closes, or YouTube does not confirm it, the file stays in the folder.\n\n"
                "Turn this on?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                self.delete_box.blockSignals(True)
                self.delete_box.setChecked(False)
                self.delete_box.blockSignals(False)
                return
        self.save_settings()

    def browse_folder(self) -> None:
        current = self.folder_edit.text().strip()
        chosen = QFileDialog.getExistingDirectory(self, "Choose the video folder", current or "")
        if not chosen:
            return
        self.folder_edit.setText(chosen)
        self._folder_edited()

    def refresh_queue(self) -> None:
        selected = self._selected_record_id()
        folder_text = self.folder_edit.text().strip()
        folder = None
        if folder_text:
            from pathlib import Path

            candidate = Path(folder_text)
            if candidate.is_dir():
                folder = candidate
            elif not self.banner.text():
                self._set_banner("That folder does not exist yet. Create it, or browse to your video folder.", "warn")
        items = build_queue(folder, self.ctx.db)
        self.detected_value.setText(str(count_detected(items)))
        self.uploaded_value.setText(str(self.ctx.db.count_published()))
        self.remaining_value.setText(str(count_remaining(items)))
        self.table.setRowCount(len(items))
        for row, item in enumerate(items):
            values = (
                item.filename,
                human_size(item.size),
                status_text(item.status),
                format_local(item.uploaded_at),
                item.youtube_url or "",
                item.error or "",
            )
            for column, value in enumerate(values):
                cell = QTableWidgetItem(value)
                if column == 0:
                    cell.setData(Qt.UserRole, item.record_id or 0)
                if column == 2:
                    cell.setForeground(QColor(STATUS_COLORS.get(item.status, "#e8eaed")))
                cell.setToolTip(value)
                self.table.setItem(row, column, cell)
        if not items and folder is not None and self.banner.text() == "":
            self.statusBar().showMessage("No videos found in this folder.")
        self._reselect(selected)

    def start_upload(self, force_one: bool) -> None:
        if self._job_active:
            return
        self.save_settings()
        from pathlib import Path

        folder = Path(self.settings.folder) if self.settings.folder else None
        if folder is None or not folder.is_dir():
            self._set_banner("Choose a folder that contains your videos.", "error")
            return
        self._job_active = True
        self._paused = False
        self._set_running_ui()
        self._set_banner("")
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.detail_label.setText("Starting")
        self.worker.submit({"type": "upload", "force_one": force_one})

    def pause_upload(self) -> None:
        if not self._job_active:
            return
        self.worker.control.pause()
        self._paused = True
        self._set_paused_ui()
        self._set_banner("Paused. Click Resume to continue.", "warn")
        self.status_value.setText("Paused")

    def resume_upload(self) -> None:
        if not self._job_active:
            return
        self.worker.control.resume()
        self._paused = False
        self._set_running_ui()
        self._set_banner("")
        self.status_value.setText("Uploading")

    def stop_upload(self) -> None:
        if not self._job_active:
            return
        self.worker.control.stop()
        self._set_banner("Stopping. The current video will stay in the folder unless YouTube already confirmed it.", "warn")
        self.stop_button.setEnabled(False)

    def open_studio(self) -> None:
        if self._job_active:
            return
        self._job_active = True
        self._paused = False
        self._set_running_ui()
        self._set_banner("Chrome is opening YouTube Studio.", "info")
        self.worker.submit({"type": "studio"})

    def allow_reupload(self) -> None:
        if self._job_active:
            return
        record_id = self._selected_record_id()
        if not record_id:
            self._set_banner("Select a video in the queue first.", "warn")
            return
        record = self.ctx.db.get(record_id)
        if record is None or record.status == "published":
            self._set_banner("Published videos are not uploaded again.", "warn")
            return
        if not record.youtube_video_id:
            self.ctx.db.allow_reupload(record_id)
            self.refresh_queue()
            self._set_banner("This video can be uploaded on the next run.", "info")
            return
        answer = QMessageBox.question(
            self,
            "Allow upload again",
            "This can create a second copy on YouTube if the video is already there.\n\n"
            "Continue only if you looked in YouTube Studio and the video is not on your channel.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.ctx.db.allow_reupload(record_id)
        self.ctx.log.info("Re-upload allowed for %s", record.filename)
        self.refresh_queue()
        self._set_banner("Re-upload allowed. The file was not deleted. Click Start Upload when you are ready.", "warn")

    def open_data_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(app_data_dir())))

    def show_about(self) -> None:
        QMessageBox.information(
            self,
            APP_NAME,
            f"{APP_NAME}\n\n"
            "Signs in through Chrome on this computer. The Google password is never stored.\n"
            "If Google asks for a check or CAPTCHA, the app pauses until you finish it.\n\n"
            f"Settings and upload history: {app_data_dir()}",
        )

    def _on_need_user(self, message: str) -> None:
        self._paused = True
        self._set_paused_ui()
        self._set_banner(message, "warn")
        self.status_value.setText("Needs you")

    def _on_progress(self, percent: int, detail: str) -> None:
        if percent < 0:
            self.progress.setRange(0, 0)
        else:
            self.progress.setRange(0, 100)
            self.progress.setValue(percent)
        self.detail_label.setText(detail)

    def _on_stage(self, filename: str, status: str) -> None:
        self.current_label.setText(f"Current video: {filename}")
        self.status_value.setText(status_text(status))

    def _on_idle(self) -> None:
        if self._closing:
            return
        self._job_active = False
        self._paused = False
        self._set_idle_ui()
        if self.status_value.text() not in {"Published", "Failed"}:
            self.status_value.setText("Idle")
        self.refresh_queue()

    def _on_failed(self, message: str) -> None:
        self._set_banner(message, "error")
        if not self._closing:
            QMessageBox.warning(self, APP_NAME, message)

    def _set_running_ui(self) -> None:
        self.start_button.setEnabled(False)
        self.next_button.setEnabled(False)
        self.studio_button.setEnabled(False)
        self.reupload_button.setEnabled(False)
        self.pause_button.setEnabled(True)
        self.resume_button.setEnabled(False)
        self.stop_button.setEnabled(True)
        self.status_value.setText("Uploading")

    def _set_paused_ui(self) -> None:
        self.start_button.setEnabled(False)
        self.next_button.setEnabled(False)
        self.studio_button.setEnabled(False)
        self.reupload_button.setEnabled(False)
        self.pause_button.setEnabled(False)
        self.resume_button.setEnabled(True)
        self.stop_button.setEnabled(True)

    def _set_idle_ui(self) -> None:
        self.start_button.setEnabled(True)
        self.next_button.setEnabled(True)
        self.studio_button.setEnabled(True)
        self.reupload_button.setEnabled(True)
        self.pause_button.setEnabled(False)
        self.resume_button.setEnabled(False)
        self.stop_button.setEnabled(False)

    def _set_banner(self, message: str, level: str = "info") -> None:
        if not message:
            self.banner.hide()
            self.banner.setText("")
            return
        name = {"info": "bannerInfo", "warn": "bannerWarn", "error": "bannerError"}.get(level, "bannerInfo")
        self.banner.setObjectName(name)
        self.banner.setText(message)
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        self.banner.show()

    def _append_log(self, line: str) -> None:
        self.log_view.appendPlainText(line)

    def _selected_record_id(self) -> int:
        row = self.table.currentRow()
        if row < 0:
            return 0
        item = self.table.item(row, 0)
        if item is None:
            return 0
        try:
            return int(item.data(Qt.UserRole) or 0)
        except (TypeError, ValueError):
            return 0

    def _reselect(self, record_id: int) -> None:
        if not record_id:
            return
        for row in range(self.table.rowCount()):
            item = self.table.item(row, 0)
            if item is not None and int(item.data(Qt.UserRole) or 0) == record_id:
                self.table.setCurrentCell(row, 0)
                return

    def _open_link(self, row: int, _column: int) -> None:
        item = self.table.item(row, 4)
        if item is None:
            return
        url = item.text().strip()
        if url.startswith("https://"):
            QDesktopServices.openUrl(QUrl(url))

    def _watch_folder(self) -> None:
        current = self.watcher.directories()
        if current:
            self.watcher.removePaths(current)
        from pathlib import Path

        folder = Path(self.folder_edit.text().strip()) if self.folder_edit.text().strip() else None
        if folder is not None and folder.is_dir():
            self.watcher.addPath(str(folder))

    def _set_combo(self, combo: QComboBox, value: object) -> None:
        for index in range(combo.count()):
            if combo.itemData(index) == value:
                combo.setCurrentIndex(index)
                return

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._job_active:
            answer = QMessageBox.question(
                self,
                "Stop the upload",
                "An upload is still running. Stop and close?\n\n"
                "The video file will not be deleted unless YouTube already confirmed it.",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                event.ignore()
                return
        self._closing = True
        self.save_settings()
        self.ctx.log.removeHandler(self._log_handler)
        self.worker.shutdown()
        self.worker.wait(8000)
        event.accept()
