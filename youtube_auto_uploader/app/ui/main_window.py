"""Main application window."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Slot
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import __app_name__, __version__
from ..config import SettingsStore
from ..database import Database
from ..logger import get_logger, setup_logging
from ..scanner import format_size, scan_folder
from ..worker import WorkerController
from .styles import DARK_THEME

log = get_logger()

STATUS_COLORS = {
    "Waiting": "#9AA0A6",
    "Uploading": "#8AB4F8",
    "Processing": "#FDD663",
    "Published": "#81C995",
    "Failed": "#F28B82",
}


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{__app_name__} v{__version__}")
        self.resize(1180, 820)
        self.setMinimumSize(960, 700)

        self.settings_store = SettingsStore()
        self.db = Database()
        setup_logging(ui_callback=self._on_log_from_logger)

        self.controller = WorkerController(self.settings_store, self.db)
        self.worker = self.controller.worker

        self._busy = False
        self._build_ui()
        self.setStyleSheet(DARK_THEME)
        self._connect_signals()
        self._load_settings_into_ui()
        self.refresh_queue()

        self._scan_timer = QTimer(self)
        self._scan_timer.setInterval(15_000)
        self._scan_timer.timeout.connect(self.refresh_queue)
        self._scan_timer.start()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(14)

        # Header
        header = QHBoxLayout()
        title = QLabel(__app_name__)
        title.setObjectName("appTitle")
        header.addWidget(title)
        header.addStretch()
        self.live_status = QLabel("Idle")
        self.live_status.setObjectName("statusLive")
        header.addWidget(self.live_status)
        root.addLayout(header)

        # Stats row
        stats = QHBoxLayout()
        stats.setSpacing(12)
        self.stat_total = self._make_stat_card("Total Videos", "0")
        self.stat_uploaded = self._make_stat_card("Uploaded", "0")
        self.stat_remaining = self._make_stat_card("Remaining", "0")
        self.stat_failed = self._make_stat_card("Failed", "0")
        for card in (self.stat_total, self.stat_uploaded, self.stat_remaining, self.stat_failed):
            stats.addWidget(card)
        root.addLayout(stats)

        # Folder + progress
        folder_box = QGroupBox("Video Folder")
        fl = QVBoxLayout(folder_box)
        row = QHBoxLayout()
        self.folder_edit = QLineEdit()
        self.folder_edit.setPlaceholderText(r"D:\movie\1\appaut")
        self.browse_btn = QPushButton("Browse…")
        self.refresh_btn = QPushButton("Refresh")
        row.addWidget(self.folder_edit, 1)
        row.addWidget(self.browse_btn)
        row.addWidget(self.refresh_btn)
        fl.addLayout(row)

        prog_row = QHBoxLayout()
        self.current_file_label = QLabel("Current: —")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_detail = QLabel("")
        self.progress_detail.setObjectName("statusLive")
        fl.addWidget(self.current_file_label)
        fl.addWidget(self.progress_bar)
        fl.addWidget(self.progress_detail)
        root.addWidget(folder_box)

        # Title / Description
        meta = QGroupBox("General Title & Description")
        ml = QVBoxLayout(meta)
        ml.addWidget(QLabel("General Title  (use {filename} for the video name)"))
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("{filename}")
        ml.addWidget(self.title_edit)
        ml.addWidget(QLabel("General Description  (use {filename} as optional variable)"))
        self.desc_edit = QPlainTextEdit()
        self.desc_edit.setPlaceholderText("Description applied to every upload…")
        self.desc_edit.setMinimumHeight(90)
        ml.addWidget(self.desc_edit)

        opts = QHBoxLayout()
        self.visibility_combo = QComboBox()
        self.visibility_combo.addItems(["public", "unlisted", "private"])
        opts.addWidget(QLabel("Visibility:"))
        opts.addWidget(self.visibility_combo)
        self.auto_delete_cb = QCheckBox("Delete local file after verified publish")
        self.auto_seq_cb = QCheckBox("Automatic sequential uploading")
        opts.addWidget(self.auto_delete_cb)
        opts.addWidget(self.auto_seq_cb)
        opts.addStretch()
        self.save_settings_btn = QPushButton("Save Settings")
        opts.addWidget(self.save_settings_btn)
        ml.addLayout(opts)
        root.addWidget(meta)

        # Controls
        controls = QHBoxLayout()
        self.start_btn = QPushButton("Start Upload")
        self.start_btn.setObjectName("primary")
        self.pause_btn = QPushButton("Pause")
        self.resume_btn = QPushButton("Resume")
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.setObjectName("danger")
        self.next_btn = QPushButton("Upload Next Video")
        self.studio_btn = QPushButton("Open YouTube Studio")
        for b in (
            self.start_btn,
            self.pause_btn,
            self.resume_btn,
            self.stop_btn,
            self.next_btn,
            self.studio_btn,
        ):
            controls.addWidget(b)
        controls.addStretch()
        root.addLayout(controls)

        # Queue table
        queue_box = QGroupBox("Video Queue")
        ql = QVBoxLayout(queue_box)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Filename", "Size", "Status", "Upload Date", "Error / URL"]
        )
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.Stretch)
        ql.addWidget(self.table)
        root.addWidget(queue_box, 1)

        # Log
        log_box = QGroupBox("Logs")
        ll = QVBoxLayout(log_box)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumHeight(140)
        ll.addWidget(self.log_view)
        root.addWidget(log_box)

    def _make_stat_card(self, label: str, value: str) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        val = QLabel(value)
        val.setObjectName("statValue")
        val.setAlignment(Qt.AlignLeft)
        lbl = QLabel(label)
        lbl.setObjectName("statLabel")
        layout.addWidget(val)
        layout.addWidget(lbl)
        card.value_label = val  # type: ignore[attr-defined]
        return card

    def _connect_signals(self) -> None:
        self.browse_btn.clicked.connect(self._browse_folder)
        self.refresh_btn.clicked.connect(self.refresh_queue)
        self.save_settings_btn.clicked.connect(self._save_settings)
        self.start_btn.clicked.connect(self._on_start)
        self.pause_btn.clicked.connect(self._on_pause)
        self.resume_btn.clicked.connect(self._on_resume)
        self.stop_btn.clicked.connect(self._on_stop)
        self.next_btn.clicked.connect(self._on_next)
        self.studio_btn.clicked.connect(self._on_studio)

        self.worker.progress.connect(self._on_progress)
        self.worker.status.connect(self._on_status)
        self.worker.video_updated.connect(self.refresh_queue)
        self.worker.manual_required.connect(self._on_manual)
        self.worker.finished_one.connect(self._on_finished_one)
        self.worker.log_line.connect(self._append_log)

        # Auto-save title/desc shortly after edits
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(800)
        self._save_timer.timeout.connect(self._save_settings)
        self.title_edit.textChanged.connect(lambda: self._save_timer.start())
        self.desc_edit.textChanged.connect(lambda: self._save_timer.start())
        self.auto_delete_cb.toggled.connect(lambda: self._save_timer.start())
        self.auto_seq_cb.toggled.connect(lambda: self._save_timer.start())
        self.visibility_combo.currentTextChanged.connect(lambda: self._save_timer.start())
        self.folder_edit.editingFinished.connect(self._save_settings)

    def _load_settings_into_ui(self) -> None:
        s = self.settings_store.settings
        self.folder_edit.setText(s.video_folder)
        self.title_edit.setText(s.general_title)
        self.desc_edit.setPlainText(s.general_description)
        self.auto_delete_cb.setChecked(s.auto_delete)
        self.auto_seq_cb.setChecked(s.auto_sequential)
        idx = self.visibility_combo.findText(s.visibility)
        if idx >= 0:
            self.visibility_combo.setCurrentIndex(idx)

    # ------------------------------------------------------------------ slots
    @Slot()
    def _browse_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(
            self, "Select Video Folder", self.folder_edit.text() or str(Path.home())
        )
        if path:
            self.folder_edit.setText(path)
            self._save_settings()
            self.refresh_queue()

    @Slot()
    def _save_settings(self) -> None:
        self.settings_store.update(
            video_folder=self.folder_edit.text().strip(),
            general_title=self.title_edit.text(),
            general_description=self.desc_edit.toPlainText(),
            auto_delete=self.auto_delete_cb.isChecked(),
            auto_sequential=self.auto_seq_cb.isChecked(),
            visibility=self.visibility_combo.currentText(),
        )

    @Slot()
    def refresh_queue(self) -> None:
        self._save_settings()
        result = scan_folder(self.settings_store.settings.video_folder, self.db)
        self.stat_total.value_label.setText(str(result.total))  # type: ignore[attr-defined]
        self.stat_uploaded.value_label.setText(str(result.published))  # type: ignore[attr-defined]
        self.stat_remaining.value_label.setText(str(result.waiting))  # type: ignore[attr-defined]
        self.stat_failed.value_label.setText(str(result.failed))  # type: ignore[attr-defined]

        self.table.setRowCount(0)
        for rec in result.videos:
            row = self.table.rowCount()
            self.table.insertRow(row)
            items = [
                rec.filename,
                format_size(rec.file_size),
                rec.status,
                rec.uploaded_at or "—",
                rec.youtube_url or rec.error or "",
            ]
            for col, text in enumerate(items):
                item = QTableWidgetItem(text)
                if col == 2:
                    item.setForeground(QColor(STATUS_COLORS.get(rec.status, "#E8EAED")))
                    font = QFont()
                    font.setBold(True)
                    item.setFont(font)
                self.table.setItem(row, col, item)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.start_btn.setEnabled(not busy)
        self.next_btn.setEnabled(not busy)
        self.studio_btn.setEnabled(not busy)

    @Slot()
    def _on_start(self) -> None:
        self._save_settings()
        folder = Path(self.settings_store.settings.video_folder)
        if not folder.is_dir():
            QMessageBox.warning(
                self,
                "Folder Not Found",
                f"Video folder does not exist:\n{folder}\n\nCreate it or choose another folder.",
            )
            return
        self.refresh_queue()
        if self.db.next_waiting() is None:
            QMessageBox.information(self, "Queue Empty", "No videos waiting to upload.")
            return
        self._set_busy(True)
        self.progress_bar.setValue(0)
        if self.settings_store.settings.auto_sequential:
            QTimer.singleShot(0, self.worker.run_sequential)
        else:
            QTimer.singleShot(0, self.worker.run_once)

    @Slot()
    def _on_next(self) -> None:
        self._save_settings()
        self._set_busy(True)
        self.progress_bar.setValue(0)
        QTimer.singleShot(0, self.worker.run_once)

    @Slot()
    def _on_pause(self) -> None:
        self.worker.request_pause()

    @Slot()
    def _on_resume(self) -> None:
        self.worker.request_resume()

    @Slot()
    def _on_stop(self) -> None:
        self.worker.request_stop()
        self._append_log("INFO", "Stop requested")
        self._set_busy(False)
        self.live_status.setText("Stopping…")

    @Slot()
    def _on_studio(self) -> None:
        self._save_settings()
        QTimer.singleShot(0, self.worker.open_studio)

    @Slot(str, int, str)
    def _on_progress(self, stage: str, percent: int, detail: str) -> None:
        self.progress_bar.setValue(max(0, min(100, percent)))
        self.progress_detail.setText(detail)
        if stage:
            self.current_file_label.setText(f"Stage: {stage}")

    @Slot(str)
    def _on_status(self, text: str) -> None:
        self.live_status.setText(text)
        if text.startswith("Uploading:"):
            self.current_file_label.setText(text)
        if text in ("Idle", "Queue empty – done", "Stopped after failure", "Paused"):
            if text != "Paused":
                self._set_busy(False)

    @Slot(str)
    def _on_manual(self, message: str) -> None:
        box = QMessageBox(self)
        box.setWindowTitle("Manual Action Required")
        box.setIcon(QMessageBox.Information)
        box.setText(message)
        box.setInformativeText(
            "Complete the action in the Chrome window, then click Resume.\n"
            "Your Google password is never requested or stored by this app."
        )
        resume = box.addButton("Resume", QMessageBox.AcceptRole)
        cancel = box.addButton("Cancel", QMessageBox.RejectRole)
        box.exec()
        self.worker.answer_manual(box.clickedButton() is resume)

    @Slot(bool, str)
    def _on_finished_one(self, success: bool, message: str) -> None:
        self._append_log("INFO" if success else "ERROR", message)
        self.refresh_queue()
        if not self.settings_store.settings.auto_sequential:
            self._set_busy(False)
        if success:
            self.progress_bar.setValue(100)

    def _on_log_from_logger(self, level: str, message: str) -> None:
        # Called from logging thread – marshal to UI
        self._append_log(level, message)

    @Slot(str, str)
    def _append_log(self, level: str, message: str) -> None:
        self.log_view.appendPlainText(f"[{level}] {message}")

    def closeEvent(self, event) -> None:  # noqa: N802
        self._save_settings()
        self.worker.request_stop()
        self.controller.shutdown()
        super().closeEvent(event)
