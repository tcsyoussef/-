@echo off
REM ============================================================
REM  Build YouTubeAutoUploader.exe on Windows 10/11
REM  Double-click this file OR run from Command Prompt.
REM ============================================================
setlocal EnableExtensions
cd /d "%~dp0"

echo.
echo === YouTube Auto Uploader – Windows Build ===
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo ERROR: Python was not found on PATH.
  echo Install Python 3.11+ from https://www.python.org/downloads/
  echo Make sure to check "Add python.exe to PATH".
  pause
  exit /b 1
)

echo [1/4] Creating virtual environment...
if not exist ".venv" (
  python -m venv .venv
)
call .venv\Scripts\activate.bat

echo [2/4] Installing dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium

echo [3/4] Building EXE with PyInstaller...
python -m PyInstaller --noconfirm --clean YouTubeAutoUploader.spec

if not exist "dist\YouTubeAutoUploader.exe" (
  echo.
  echo BUILD FAILED – EXE not found.
  pause
  exit /b 1
)

echo [4/4] Preparing release folder...
if not exist "release" mkdir release
copy /Y "dist\YouTubeAutoUploader.exe" "release\YouTubeAutoUploader.exe" >nul
copy /Y "README.md" "release\README.md" >nul
copy /Y "FIRST_RUN.txt" "release\FIRST_RUN.txt" >nul

echo.
echo ============================================================
echo  SUCCESS
echo  Executable: dist\YouTubeAutoUploader.exe
echo  Also copied to: release\YouTubeAutoUploader.exe
echo ============================================================
echo.
echo First run: open FIRST_RUN.txt in the release folder.
echo.
pause
endlocal
