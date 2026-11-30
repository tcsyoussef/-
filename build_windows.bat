@echo off
setlocal
cd /d "%~dp0"
py -3 -m pip install -r requirements-dev.txt
py -3 -m playwright install chromium
py -3 tools\make_icon.py
py -3 -m PyInstaller --noconfirm --clean YouTubeAutoUploader.spec
echo.
echo The app is dist\YouTubeAutoUploader.exe
endlocal
