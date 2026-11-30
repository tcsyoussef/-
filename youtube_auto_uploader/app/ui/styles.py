"""Refined dark theme – charcoal + YouTube red, clean production look."""

DARK_THEME = """
* {
    font-family: "Segoe UI Semibold", "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
    color: #F1F3F4;
}

QMainWindow, QWidget#central {
    background-color: #0B0D10;
}

QWidget#heroBand {
    background-color: qlineargradient(
        x1:0, y1:0, x2:1, y2:1,
        stop:0 #14181F,
        stop:0.55 #10141A,
        stop:1 #1A0F10
    );
    border: 1px solid #232833;
    border-radius: 16px;
}

QLabel#brandMark {
    font-size: 11px;
    font-weight: 700;
    color: #FF4444;
    letter-spacing: 2.2px;
}

QLabel#appTitle {
    font-size: 28px;
    font-weight: 800;
    color: #FFFFFF;
    letter-spacing: -0.4px;
}

QLabel#appSubtitle {
    font-size: 13px;
    color: #9AA3AF;
    font-weight: 400;
}

QLabel#statusPill {
    background-color: #1A2330;
    color: #8AB4F8;
    border: 1px solid #2A3A4F;
    border-radius: 20px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
}

QFrame#statCard {
    background-color: rgba(255, 255, 255, 0.03);
    border: 1px solid #242A35;
    border-radius: 12px;
}

QLabel#statValue {
    font-size: 26px;
    font-weight: 800;
    color: #FFFFFF;
}

QLabel#statLabel {
    font-size: 11px;
    font-weight: 600;
    color: #8B949E;
    letter-spacing: 0.6px;
}

QFrame#panel {
    background-color: #11151C;
    border: 1px solid #232833;
    border-radius: 14px;
}

QLabel#panelTitle {
    font-size: 12px;
    font-weight: 700;
    color: #8B949E;
    letter-spacing: 1.1px;
}

QLabel#fieldLabel {
    font-size: 12px;
    font-weight: 600;
    color: #C2C8D0;
}

QLineEdit, QPlainTextEdit, QComboBox {
    background-color: #0A0C10;
    border: 1px solid #2A313D;
    border-radius: 8px;
    padding: 10px 12px;
    selection-background-color: #C62828;
    color: #F1F3F4;
}

QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border: 1px solid #FF4444;
    background-color: #0E1116;
}

QPlainTextEdit {
    padding: 10px;
}

QComboBox::drop-down {
    border: none;
    width: 28px;
}

QComboBox QAbstractItemView {
    background-color: #151A22;
    border: 1px solid #2A313D;
    selection-background-color: #2A1820;
    outline: 0;
}

QPushButton {
    background-color: #1A2030;
    border: 1px solid #2E3646;
    border-radius: 9px;
    padding: 10px 16px;
    font-weight: 700;
    color: #E8EAED;
    min-height: 18px;
}

QPushButton:hover {
    background-color: #242C3E;
    border-color: #3A4458;
}

QPushButton:pressed {
    background-color: #151A24;
}

QPushButton:disabled {
    color: #5C6573;
    background-color: #12161E;
    border-color: #1E2430;
}

QPushButton#primary {
    background-color: #FF0000;
    border: 1px solid #FF0000;
    color: #FFFFFF;
    padding: 12px 22px;
    font-size: 14px;
}

QPushButton#primary:hover {
    background-color: #E10600;
    border-color: #E10600;
}

QPushButton#primary:pressed {
    background-color: #C10000;
}

QPushButton#ghost {
    background-color: transparent;
    border: 1px solid #2E3646;
}

QPushButton#ghost:hover {
    background-color: #1A2030;
}

QPushButton#danger {
    background-color: transparent;
    border: 1px solid #5A2A2A;
    color: #FF8A80;
}

QPushButton#danger:hover {
    background-color: #2A1515;
    border-color: #8A3A3A;
}

QProgressBar {
    background-color: #0A0C10;
    border: 1px solid #2A313D;
    border-radius: 8px;
    text-align: center;
    min-height: 12px;
    max-height: 14px;
    color: transparent;
}

QProgressBar::chunk {
    background-color: qlineargradient(
        x1:0, y1:0, x2:1, y2:0,
        stop:0 #FF0000, stop:1 #FF5252
    );
    border-radius: 7px;
}

QLabel#progressText {
    font-size: 12px;
    color: #9AA3AF;
}

QLabel#currentFile {
    font-size: 13px;
    font-weight: 600;
    color: #E8EAED;
}

QTableWidget {
    background-color: #0A0C10;
    alternate-background-color: #0E1218;
    border: 1px solid #232833;
    border-radius: 12px;
    gridline-color: transparent;
    selection-background-color: #24161A;
    outline: 0;
}

QTableWidget::item {
    padding: 8px;
    border-bottom: 1px solid #1A1F28;
}

QHeaderView::section {
    background-color: #11151C;
    color: #8B949E;
    border: none;
    border-bottom: 1px solid #232833;
    padding: 10px 8px;
    font-weight: 700;
    font-size: 11px;
    letter-spacing: 0.5px;
}

QCheckBox {
    spacing: 10px;
    color: #C2C8D0;
    font-weight: 500;
}

QCheckBox::indicator {
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1px solid #3A4155;
    background: #0A0C10;
}

QCheckBox::indicator:checked {
    background: #FF0000;
    border-color: #FF0000;
}

QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 4px 2px;
}

QScrollBar::handle:vertical {
    background: #2A313D;
    border-radius: 4px;
    min-height: 28px;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

QPlainTextEdit#logView {
    font-family: "Cascadia Code", "Consolas", "Courier New", monospace;
    font-size: 11px;
    background-color: #07090C;
    color: #8B949E;
    border: 1px solid #1C222C;
    border-radius: 10px;
}
"""
