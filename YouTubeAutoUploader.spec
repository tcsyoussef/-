# -*- mode: python ; coding: utf-8 -*-
"""Package YouTube Auto Uploader as one Windows executable."""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

playwright_datas, playwright_binaries, playwright_hidden = collect_all("playwright")
hidden = list(playwright_hidden) + [
    "youtube_uploader",
    "youtube_uploader.app",
    "youtube_uploader.gui.main_window",
    "youtube_uploader.worker",
    "youtube_uploader.browser",
    "youtube_uploader.studio",
    "greenlet",
]
icon = "assets/app.ico" if Path("assets/app.ico").exists() else None

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=playwright_binaries,
    datas=playwright_datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "numpy", "pandas", "pytest"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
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
    icon=icon,
)
