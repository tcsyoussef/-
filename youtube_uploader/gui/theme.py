"""Dark theme and the application icon."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPolygon

STYLESHEET = """
QWidget {
    background: #12141a;
    color: #e8eaed;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QMainWindow, QDialog {
    background: #12141a;
}
QFrame#card {
    background: #1b1f27;
    border: 1px solid #2d3340;
    border-radius: 12px;
}
QFrame#header {
    background: #171b22;
    border: 1px solid #2d3340;
    border-radius: 14px;
}
QLabel#title {
    font-size: 22px;
    font-weight: 700;
    background: transparent;
}
QLabel#subtitle, QLabel#muted {
    color: #9aa3b2;
    background: transparent;
}
QLabel#statValue {
    font-size: 26px;
    font-weight: 700;
    background: transparent;
}
QLabel#bannerInfo, QLabel#bannerWarn, QLabel#bannerError {
    border-radius: 10px;
    padding: 10px 12px;
}
QLabel#bannerInfo {
    background: #1e293b;
    color: #dbeafe;
}
QLabel#bannerWarn {
    background: #3a2f16;
    color: #fde68a;
}
QLabel#bannerError {
    background: #3f1d24;
    color: #fecdd3;
}
QLineEdit, QComboBox {
    background: #0e1014;
    border: 1px solid #343b4a;
    border-radius: 8px;
    padding: 8px;
    selection-background-color: #7f1d1d;
    selection-color: #ffffff;
}
QPlainTextEdit, QTextEdit {
    background: #0e1014;
    border: 1px solid #343b4a;
    border-radius: 8px;
    padding: 0px;
    selection-background-color: #7f1d1d;
    selection-color: #ffffff;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QTableWidget {
    background: #12141a;
    alternate-background-color: #191d25;
    border: 1px solid #2d3340;
    border-radius: 10px;
    gridline-color: #2d3340;
    selection-background-color: #3a2430;
    selection-color: #ffffff;
}
QHeaderView::section {
    background: #1b1f27;
    color: #9aa3b2;
    border: none;
    border-bottom: 1px solid #2d3340;
    padding: 8px;
    font-weight: 600;
}
QPushButton {
    background: #2a3140;
    border: 1px solid #3c4558;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background: #364056;
}
QPushButton:disabled {
    color: #6b7280;
    background: #1a1e27;
    border-color: #2a3140;
}
QPushButton#primary {
    background: #e11d2e;
    border: none;
    color: white;
}
QPushButton#primary:hover {
    background: #ff3344;
}
QPushButton#primary:disabled {
    background: #5c2430;
    color: #d1d5db;
}
QPushButton#stop {
    background: #3f1d24;
    border: 1px solid #7f1d1d;
    color: #fecdd3;
}
QPushButton#stop:disabled {
    background: #1a1e27;
    color: #6b7280;
    border: 1px solid #2a3140;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid #6b7280;
    border-radius: 4px;
    background: #0e1014;
}
QCheckBox::indicator:checked {
    background: #e11d2e;
    border-color: #e11d2e;
}
QProgressBar {
    background: #0e1014;
    border: 1px solid #343b4a;
    border-radius: 7px;
    text-align: center;
    color: #e8eaed;
    min-height: 18px;
}
QProgressBar::chunk {
    background: #e11d2e;
    border-radius: 6px;
}
QCheckBox {
    spacing: 8px;
    background: transparent;
}
QSplitter::handle {
    background: #2d3340;
    height: 6px;
}
QStatusBar {
    background: #171b22;
    color: #9aa3b2;
}
QScrollBar:vertical {
    background: #12141a;
    width: 12px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #3c4558;
    border-radius: 6px;
    min-height: 24px;
}
QMenu {
    background: #1b1f27;
    border: 1px solid #2d3340;
}
QMenu::item:selected {
    background: #3a2430;
}
"""


def app_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#e11d2e"))
    painter.drawRoundedRect(2, 2, 60, 60, 14, 14)
    painter.setBrush(QColor("#ffffff"))
    painter.drawPolygon(QPolygon([QPoint(26, 18), QPoint(26, 46), QPoint(48, 32)]))
    painter.end()
    return QIcon(pixmap)


STATUS_COLORS = {
    "waiting": "#d1d5db",
    "uploading": "#93c5fd",
    "processing": "#fbbf24",
    "published": "#4ade80",
    "failed": "#f87171",
}


def status_text(status: str) -> str:
    labels = {
        "waiting": "Waiting",
        "uploading": "Uploading",
        "processing": "Processing",
        "published": "Published",
        "failed": "Failed",
    }
    return labels.get(status, status.capitalize() if status else "")
