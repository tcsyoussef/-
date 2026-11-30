# YouTube Auto Uploader

Windows app that uploads the videos in one folder to your YouTube channel through Google Chrome.

## Run it

The program is `dist/YouTubeAutoUploader.exe`. Copy that file to your Windows 10 or Windows 11 PC. Python does not need to be installed.

1. Install [Google Chrome](https://www.google.com/chrome/) if it is not already installed.
2. Double-click `YouTubeAutoUploader.exe`.
3. The first time, Windows may say the publisher is unknown. This copy is not code-signed. Choose **More info**, then **Run anyway**.
4. The window can take a few seconds to appear.

The video folder starts as `D:\movie\1\appaut`. Use **Browse folder** if your videos are somewhere else. Only video files directly in that folder are used. Files in subfolders are left alone.

## Sign in once

Click **Open YouTube Studio**. Chrome opens. Sign in there yourself.

This app never asks for your Google password and does not store it. The sign-in stays in a Chrome profile that belongs to this app, so you should not have to sign in every time.

If Google shows a check, a CAPTCHA, or an account verification, finish it in the Chrome window, then click **Resume**. The app will not bypass those checks.

## Title and description

**General Title** and **General Description** are reused for every video. `{filename}` is replaced with the file name without its extension. Example: title `Summer Films - {filename}` and file `City Lights.mp4` becomes `Summer Films - City Lights`.

These fields are saved on this PC and are still there after you close the app.

Publishing starts as **Private**. Change it to Unlisted or Public only when you want that.

## What happens to the files

Click **Start Upload** to upload one video, or turn on **Upload the next videos automatically** first if you want it to continue through the folder. **Upload Next Video** always uploads only one.

A file is moved to the Recycle Bin only when all of these are true:

- You turned on **After YouTube confirms publish, move the file to the Recycle Bin**.
- YouTube showed a real video link.
- YouTube confirmed the video was published or saved.

If the upload fails, Chrome closes, the connection drops, or YouTube does not confirm it, the file stays in the folder. The app will not upload that same file again by itself when YouTube may already have it. Select the row and click **Allow re-upload** only after you have checked YouTube Studio and the video is not on your channel.

## Where your data is kept

`C:\Users\<you>\AppData\Roaming\YouTubeAutoUploader\`

- `settings.json` — folder, title, and description
- `library.db` — upload history, including the YouTube link
- `logs\uploader.log` — detailed log
- `chrome-profile\` — the Chrome sign-in for this app

The **File** menu can open that folder.

## What was tested

`dist/YouTubeAutoUploader.exe` was built on a Windows machine and then run with Python removed from the path. Its built-in check passed all 12 items: folder scanning, title and description templates, deletion safety, restart recovery, upload rules, the browser driver packed inside the program, and the window.

The same checks also cover a local browser rehearsal of the upload steps: open the upload window, fill the title and description, set Private, and accept a result only when the page confirms it. Opening `https://studio.youtube.com/` reaches Google's sign-in page, and the app treats that as "sign in required."

A real upload to your channel was not run. That step needs you to sign in on your PC.
