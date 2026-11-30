# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for YouTube Auto Uploader (build on Windows)."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_data_files

block_cipher = None
root = Path(SPECPATH)

playwright_datas, playwright_binaries, playwright_hidden = collect_all("playwright")
pyside_datas, pyside_binaries, pyside_hidden = collect_all("PySide6")

a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=playwright_binaries + pyside_binaries,
    datas=playwright_datas + pyside_datas + collect_data_files("app"),
    hiddenimports=[
        "PySide6.QtCore",
        "PySide6.QtGui",
        "PySide6.QtWidgets",
        "playwright",
        "playwright.sync_api",
        "playwright._impl",
        "greenlet",
        "app",
        "app.config",
        "app.database",
        "app.logger",
        "app.paths",
        "app.scanner",
        "app.uploader",
        "app.worker",
        "app.ui",
        "app.ui.main_window",
        "app.ui.styles",
    ]
    + playwright_hidden
    + pyside_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide6.QtWebEngine",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.QtBluetooth",
        "PySide6.QtMultimedia",
        "PySide6.QtLocation",
        "PySide6.QtSensors",
        "PySide6.QtPdf",
        "tkinter",
        "matplotlib",
        "numpy",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="YouTubeAutoUploader",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
