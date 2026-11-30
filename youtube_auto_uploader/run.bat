@echo off
cd /d "%~dp0"
if exist "dist\YouTubeAutoUploader.exe" (
  start "" "dist\YouTubeAutoUploader.exe"
  exit /b 0
)
if exist "release\YouTubeAutoUploader.exe" (
  start "" "release\YouTubeAutoUploader.exe"
  exit /b 0
)
echo EXE not found. Run build_windows.bat first, or use:
echo   python main.py
pause
