"""Dark professional theme for YouTube Auto Uploader."""

DARK_THEME = """
* {
    font-family: "Segoe UI", "SF Pro Display", "Helvetica Neue", Arial, sans-serif;
    font-size: 13px;
    color: #E8EAED;
}

QMainWindow, QWidget#central {
    background-color: #12141A;
}

QFrame#card, QGroupBox {
    background-color: #1A1D27;
    border: 1px solid #2A2F3D;
    border-radius: 10px;
    margin-top: 8px;
    padding: 12px;
}

QGroupBox::title {
    subcontrol-origin: margin;
    left: 14px;
    padding: 0 6px;
    color: #9AA0A6;
    font-weight: 600;
}

QLabel#appTitle {
    font-size: 22px;
    font-weight: 700;
    color: #FFFFFF;
    letter-spacing: 0.3px;
}

QLabel#sectionTitle {
    font-size: 12px;
    font-weight: 600;
    color: #9AA0A6;
    text-transform: uppercase;
    letter-spacing: 0.8px;
}

QLabel#statValue {
    font-size: 24px;
    font-weight: 700;
    color: #FFFFFF;
}

QLabel#statLabel {
    font-size: 11px;
    color: #9AA0A6;
}

QLabel#statusLive {
    font-size: 13px;
    color: #8AB4F8;
}

QLineEdit, QTextEdit, QPlainTextEdit, QComboBox {
    background-color: #0E1016;
    border: 1px solid #2A2F3D;
    border-radius: 6px;
    padding: 8px 10px;
    selection-background-color: #3D5AFE;
}

QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border: 1px solid #5B8DEF;
}

QComboBox::drop-down {
    border: none;
    width: 24px;
}

QComboBox QAbstractItemView {
    background-color: #1A1D27;
    border: 1px solid #2A2F3D;
    selection-background-color: #2A3555;
}

QPushButton {
    background-color: #2A2F3D;
    border: 1px solid #3A4155;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 600;
    color: #E8EAED;
}

QPushButton:hover {
    background-color: #343B4F;
}

QPushButton:pressed {
    background-color: #222633;
}

QPushButton:disabled {
    color: #6B7280;
    background-color: #1A1D27;
    border-color: #252836;
}

QPushButton#primary {
    background-color: #FF0000;
    border: 1px solid #FF0000;
    color: #FFFFFF;
}

QPushButton#primary:hover {
    background-color: #E60000;
}

QPushButton#primary:pressed {
    background-color: #CC0000;
}

QPushButton#danger {
    background-color: #3A1F1F;
    border: 1px solid #7A3030;
    color: #FF8A80;
}

QPushButton#danger:hover {
    background-color: #4A2828;
}

QProgressBar {
    background-color: #0E1016;
    border: 1px solid #2A2F3D;
    border-radius: 6px;
    text-align: center;
    height: 18px;
    color: #E8EAED;
}

QProgressBar::chunk {
    background-color: #FF0000;
    border-radius: 5px;
}

QTableWidget {
    background-color: #0E1016;
    alternate-background-color: #14171F;
    border: 1px solid #2A2F3D;
    border-radius: 8px;
    gridline-color: #222633;
    selection-background-color: #2A3555;
}

QHeaderView::section {
    background-color: #1A1D27;
    color: #9AA0A6;
    border: none;
    border-bottom: 1px solid #2A2F3D;
    border-right: 1px solid #222633;
    padding: 8px;
    font-weight: 600;
}

QCheckBox {
    spacing: 8px;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 3px;
    border: 1px solid #3A4155;
    background: #0E1016;
}

QCheckBox::indicator:checked {
    background: #FF0000;
    border-color: #FF0000;
}

QScrollBar:vertical {
    background: #12141A;
    width: 10px;
    margin: 0;
}

QScrollBar::handle:vertical {
    background: #2A2F3D;
    border-radius: 5px;
    min-height: 30px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QPlainTextEdit#logView {
    font-family: "Cascadia Code", "Consolas", "Courier New", monospace;
    font-size: 11px;
    background-color: #0A0C10;
    color: #A8B0BD;
}
"""
