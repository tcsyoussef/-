# YouTube Auto Uploader

Windows desktop app that uploads videos from a local folder to your YouTube channel using Google Chrome.

**Executable:** `dist\YouTubeAutoUploader.exe`

## Quick start

1. Install [Google Chrome](https://www.google.com/chrome/).
2. Put videos in `D:\movie\1\appaut` (or pick another folder in the app).
3. Run `YouTubeAutoUploader.exe`.
4. Set **General Title** / **General Description** (optional `{filename}`).
5. Click **Open YouTube Studio** and sign in once.
6. Click **Start Upload** or **Upload Next Video**.

## What it does

- Scans the folder for video files (mp4, mkv, mov, avi, webm, …)
- Uploads the next waiting video through YouTube Studio
- Fills title & description from your templates
- Sets visibility (public / unlisted / private)
- Waits for upload completion (not fixed sleep timers)
- Verifies publish success and records the YouTube URL/ID
- Deletes the local file **only** after verified success (optional)
- Remembers progress in a local SQLite database (no duplicate uploads)

## Controls

| Button | Action |
|--------|--------|
| Start Upload | Upload next video (or whole queue if sequential is on) |
| Pause / Resume | Pause mid-upload waits / continue |
| Stop | Cancel current run (file is kept) |
| Upload Next Video | Process exactly one waiting video |
| Open YouTube Studio | Launch Chrome to your Studio (for login) |

## Safety

- Never stores your Google password
- Never deletes a file if upload/publish verification fails
- Only deletes files inside the configured video folder
- CAPTCHA / extra Google verification → app pauses and asks you to continue

## Data location

`%LOCALAPPDATA%\YouTubeAutoUploader\`

- `settings.json` – title, description, folder, options  
- `upload_history.db` – upload history  
- `chrome_profile\` – signed-in Chrome session  
- `logs\app.log` – detailed logs  

## Build from source (Windows)

```bat
build_windows.bat
```

Creates `dist\YouTubeAutoUploader.exe`.

Requirements: Python 3.11+, Google Chrome.

## Run from source

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
python main.py
```
