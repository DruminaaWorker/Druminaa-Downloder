<p align="center"><img src="druminaa_logo.svg" width="96" alt="Druminaa logo"></p>

<h1 align="center">YouTube Downloader</h1>

<p align="center">A simple Windows app to download a video, or just its audio, from links you paste.</p>

## Features

- Paste one link or many; duplicate links and the same video behind different links are skipped
- Video with audio (MP4) or audio only (MP3 320/192/128 kbps, or original M4A)
- Choose the quality, with the total download size shown for each option
- Checks free disk space before downloading
- Light and dark mode (follows Windows), full keyboard support
- Bad links can be replaced or skipped without starting over

## Download

From the [Releases](../../releases) page, get either:

- **`YouTube-Downloader-Setup.exe`** (recommended): installs the app with a Start menu entry.
  Uninstall it from **Settings → Apps → Installed apps**.
- **`YouTube-Downloader.zip`** (portable): unzip and run `YouTube Downloader.exe`.
  Keep `ffmpeg.exe` and `ffprobe.exe` in the same folder. Uninstall by deleting the folder.

Windows may show a SmartScreen warning because the app is not code-signed:
click **More info → Run anyway**.

## Run from source

Needs Python 3.12+ with Tk 9 and [ffmpeg](https://ffmpeg.org/) on your PATH.

```powershell
pip install -r requirements.txt
python ytdl_gui.py       # window
python ytdl.py           # terminal version
python ytdl.py --selftest
```

## Build the .exe

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

The app is written to `release\YouTube Downloader\`, plus `release\YouTube-Downloader.zip`.
If [Inno Setup 6](https://jrsoftware.org/isinfo.php) is installed (`winget install JRSoftware.InnoSetup`),
it also makes `release\YouTube-Downloader-Setup.exe`.

## Legal

Use this app only for content you own or have permission to download, and follow
YouTube's Terms of Service and your local copyright law. See [TERMS.md](TERMS.md).
This project is not affiliated with YouTube or Google.

## License

[MIT](LICENSE) © 2026 Druminaa

Third-party parts: [yt-dlp](https://github.com/yt-dlp/yt-dlp) (Unlicense),
[sv-ttk](https://github.com/rdbende/Sun-Valley-ttk-theme) (MIT), and the release
download bundles [FFmpeg](https://ffmpeg.org/) (GPL v3, build from
[gyan.dev](https://www.gyan.dev/ffmpeg/builds/), source at https://ffmpeg.org/download.html).
