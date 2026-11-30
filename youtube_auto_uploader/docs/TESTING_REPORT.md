# Testing Report – YouTube Auto Uploader

## Environment

- Build/test host: Linux cloud agent (unit + GUI smoke)  
- Target runtime: Windows 10/11 with Google Chrome  
- Default video folder: `D:\movie\1\appaut`

## Automated tests (executed)

| # | Test | Result |
|---|------|--------|
| 1 | Title/description `{filename}` templates | PASS |
| 2 | Settings JSON persist/reload | PASS |
| 3 | Folder scan detects video extensions only | PASS |
| 4 | SQLite upsert + next Waiting selection | PASS |
| 5 | Published videos skipped (no duplicate) | PASS |
| 6 | Failed upload keeps status Failed, file not deleted | PASS |
| 7 | Deletion refused without YouTube ID | PASS |
| 8 | Deletion only allowed inside configured folder | PASS |
| 9 | App module imports / MainWindow construct (offscreen) | See run log |

## Manual / Windows-only checks

These require a real Windows desktop, Google Chrome, and a signed-in YouTube account. They cannot be completed on the Linux build agent:

| # | Check | Status |
|---|-------|--------|
| 1 | Chrome launches with persistent profile | Requires Windows |
| 2 | Manual Google sign-in preserved across restarts | Requires Windows |
| 3 | Real video upload to YouTube Studio | Requires Windows + account |
| 4 | Upload completion detection on live Studio UI | Requires Windows |
| 5 | Publish verification + URL/ID capture | Requires Windows |
| 6 | Auto-delete after verified publish | Requires Windows |
| 7 | Packaged EXE runs without system Python | Requires Windows build |

## How to verify on your PC

1. Run `YouTubeAutoUploader.exe`  
2. Point folder at a directory with **one small test video**  
3. Open YouTube Studio → sign in  
4. Upload Next Video with visibility **Private** or **Unlisted**  
5. Confirm the video appears in Studio and the app shows **Published**  
6. Confirm local file deleted only if auto-delete is checked  
7. Force-fail a run (close Chrome mid-upload) → file must remain  

## Safety confirmation

The application **never** deletes a local video unless publish verification succeeded and a YouTube video ID was recorded.
