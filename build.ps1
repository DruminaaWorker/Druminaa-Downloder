# Builds release\YouTube Downloader\ with the .exe and ffmpeg beside it.
# Run: powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$name = "YouTube Downloader"
$out = "release\$name"

python ytdl.py --selftest
if ($LASTEXITCODE) { throw "selftest failed" }

python -m pip install --quiet --upgrade pyinstaller yt-dlp sv-ttk pillow

# .exe icon: render the SVG with Tk, then pack every Windows icon size into one .ico
New-Item -ItemType Directory -Force build | Out-Null
python -c "import tkinter as tk; r = tk.Tk(); r.withdraw(); tk.PhotoImage(master=r, file='druminaa_logo.svg', format='svg -scaletoheight 256').write('build/logo.png', format='png')"
python -c "from PIL import Image; Image.open('build/logo.png').save('build/logo.ico', sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])"
if ($LASTEXITCODE) { throw "icon failed" }

# Paths are absolute: PyInstaller resolves them from --specpath, not from here
python -m PyInstaller --noconfirm --clean --onefile --windowed --name $name `
    --icon "$PSScriptRoot\build\logo.ico" --add-data "$PSScriptRoot\druminaa_logo.svg;." --add-data "$PSScriptRoot\TERMS.md;." `
    --collect-all yt_dlp --collect-all yt_dlp_ejs --collect-all sv_ttk `
    --workpath build --distpath build\dist --specpath build ytdl_gui.py
if ($LASTEXITCODE) { throw "PyInstaller failed" }

if (Test-Path $out) { Remove-Item -Recurse -Force $out }
New-Item -ItemType Directory -Force $out | Out-Null
Copy-Item "build\dist\$name.exe" $out

# ffmpeg merges video+audio and makes MP3s; without it only single-file formats work
$ffmpeg = (Get-Command ffmpeg -ErrorAction SilentlyContinue).Source
if ($ffmpeg) {
    $bin = Split-Path $ffmpeg
    Copy-Item "$bin\ffmpeg.exe", "$bin\ffprobe.exe" $out
} else {
    Write-Warning "ffmpeg not on PATH: the build works only on PCs that have ffmpeg installed."
}
Copy-Item LICENSE, TERMS.md $out

# The file to upload to GitHub Releases
Compress-Archive -Path $out -DestinationPath "release\YouTube-Downloader.zip" -Force

# Installer (shows in Settings > Apps); needs Inno Setup 6
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    & $iscc /Q installer.iss
    if ($LASTEXITCODE) { throw "Inno Setup failed" }
    Write-Host "Done: release\YouTube-Downloader-Setup.exe"
} else {
    Write-Warning "No installer made: install Inno Setup with  winget install JRSoftware.InnoSetup  and build again."
}
Write-Host "Done: $out and release\YouTube-Downloader.zip"
