# Technical Documentation – YouTube Auto Uploader

## Architecture

```
main.py
  └─ MainWindow (PySide6)
       ├─ SettingsStore  →  %LOCALAPPDATA%/YouTubeAutoUploader/settings.json
       ├─ Database       →  upload_history.db (SQLite)
       ├─ scanner        →  folder ↔ DB sync
       └─ UploadWorker (QThread)
            └─ YouTubeUploader (Playwright)
                 └─ Persistent Chrome profile (channel="chrome")
```

## Components

| Module | Role |
|--------|------|
| `app/config.py` | Title/description templates, folder, visibility, auto-delete |
| `app/database.py` | Upload history, statuses, duplicate prevention |
| `app/scanner.py` | Detect video files, sync queue |
| `app/uploader.py` | Studio navigation, file select, metadata, wait, publish |
| `app/worker.py` | Thread bridge, pause/stop, safe deletion |
| `app/ui/main_window.py` | Dark-theme dashboard |

## Upload pipeline

1. Scan folder → upsert Waiting rows  
2. Pick next Waiting file not already Published  
3. Launch/reuse Chrome with persistent profile  
4. Open Studio → ensure signed in (manual if needed)  
5. Open Create → Upload videos → `input[type=file].set_input_files`  
6. Fill title/description, “not for kids”, Next → visibility  
7. Poll page until upload % complete / checks started  
8. Click Publish/Save → extract 11-char video ID  
9. Mark Published in DB with URL  
10. If auto-delete: verify ID + path sandbox → `unlink`  

## Deletion rules (hard)

Delete only when **all** are true:

- Setting `auto_delete` is enabled  
- DB status is `Published`  
- Non-empty `youtube_id` matches the just-verified upload  
- File path resolves inside the configured video folder  
- Extension is a known video type  

On any failure path, the original file is left untouched.

## Browser automation notes

- Uses Playwright `launch_persistent_context` with `channel="chrome"` so the real Google Chrome install is used.  
- Falls back to bundled Chromium if Chrome is missing.  
- Selectors are multi-strategy (CSS + text) because Studio DOM changes often.  
- No CAPTCHA bypass, no credential storage, no anti-bot evasion beyond normal persistent profile.

## Packaging

PyInstaller one-file windowed EXE (`YouTubeAutoUploader.spec`).  
Playwright browser binaries for Chromium are installed separately via `playwright install` during build; at runtime the preferred path is the system Chrome channel.
