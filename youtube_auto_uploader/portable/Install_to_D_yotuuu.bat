@echo off
setlocal
set DEST=D:\yotuuu
echo.
echo Installing YouTube Auto Uploader to %DEST% ...
if not exist "%DEST%" mkdir "%DEST%"
copy /Y "%~dp0YouTubeAutoUploader.exe" "%DEST%\YouTubeAutoUploader.exe" >nul
copy /Y "%~dp0FIRST_RUN.txt" "%DEST%\FIRST_RUN.txt" >nul
copy /Y "%~dp0README.txt" "%DEST%\README.txt" >nul
echo.
echo Done.
echo Open: %DEST%\YouTubeAutoUploader.exe
echo.
start "" "%DEST%"
pause
