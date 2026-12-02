"""YouTube video / audio downloader built on yt-dlp.

Run:         python ytdl.py
Self-check:  python ytdl.py --selftest
Needs:       pip install yt-dlp, and ffmpeg on PATH (merging video+audio, MP3).
"""
import re
import shutil
import sys
from pathlib import Path

import yt_dlp

AUTO_FOLDER = Path.home() / "Downloads" / "YTDownloads"
MP3_BITRATES = (320, 192, 128)
VIDEO, AUDIO = "video", "audio"


class _Quiet:
    """yt-dlp prints errors itself; we show them once, in our own words."""
    def debug(self, msg): pass
    def warning(self, msg): pass
    def error(self, msg): pass


BASE_OPTS = {"quiet": True, "no_warnings": True, "noplaylist": True, "logger": _Quiet()}
# Packaged .exe: use an ffmpeg.exe shipped next to it, else whatever is on PATH
_APP_DIR = Path(sys.executable).parent
if getattr(sys, "frozen", False) and (_APP_DIR / "ffmpeg.exe").exists():
    BASE_OPTS["ffmpeg_location"] = str(_APP_DIR)


# ---------------------------------------------------------------- engine
def probe(url):
    """Checks a link. Returns its info, raises if the link does not work."""
    with yt_dlp.YoutubeDL(BASE_OPTS) as ydl:
        info = ydl.extract_info(url, download=False)
    if info.get("_type") == "playlist":
        raise ValueError("ERROR: this is a playlist link, paste a single video link")
    return info


def _has_video(f): return f.get("vcodec") not in (None, "none")
def _has_audio(f): return f.get("acodec") not in (None, "none")
def _is_video(f): return _has_video(f) and (f.get("height") or 0) > 0


def _size(f, duration):
    if not f:
        return 0
    return int(f.get("filesize") or f.get("filesize_approx")
               or (f.get("tbr") or 0) * 125 * (duration or 0))  # kbit/s -> bytes


def _best_audio(info):
    audios = [f for f in info.get("formats") or [] if _has_audio(f) and not _has_video(f)]
    return max(audios, key=lambda f: (f.get("ext") == "m4a", f.get("abr") or f.get("tbr") or 0),
               default=None)


def pick(info, mode, key):
    """Format for one item. key = height for video, MP3 kbps for audio (0 = original).
    Returns (yt-dlp selector, estimated bytes, actual height)."""
    duration = info.get("duration") or 0
    if mode == AUDIO:
        if key:
            return "bestaudio/best", int(key * 125 * duration), 0
        return "bestaudio[ext=m4a]/bestaudio/best", _size(_best_audio(info), duration), 0

    videos = [f for f in info.get("formats") or [] if _is_video(f)]
    if not videos:
        return "best", 0, 0
    heights = {f["height"] for f in videos}
    # A video that lacks the wanted quality uses its nearest lower one.
    height = max((h for h in heights if h <= key), default=min(heights))
    # Prefer H.264 (plays everywhere), then the highest bitrate.
    video = max((f for f in videos if f["height"] == height),
                key=lambda f: (str(f.get("vcodec")).startswith("avc"), f.get("tbr") or 0))
    fid = video["format_id"]
    if _has_audio(video):
        return f"{fid}/best", _size(video, duration), height
    v, a = _size(video, duration), _size(_best_audio(info), duration)
    return f"{fid}+bestaudio[ext=m4a]/{fid}+bestaudio/best", (v + a if v and a else 0), height


def quality_options(infos, mode):
    """Qualities across all items: (label, key, total bytes, some sizes unknown)."""
    if mode == VIDEO:
        heights = sorted({f["height"] for i in infos for f in i.get("formats") or [] if _is_video(f)},
                         reverse=True)
        rows = [(f"{h}p", h) for h in heights] or [("Best available", 100000)]
    else:
        rows = [(f"MP3 {k} kbps", k) for k in MP3_BITRATES] + [("Original M4A (no conversion)", 0)]
    out = []
    for label, key in rows:
        sizes = [pick(i, mode, key)[1] for i in infos]
        out.append((label, key, sum(sizes), any(s <= 0 for s in sizes)))
    return out


def download(url, info, mode, key, folder, on_progress=None):
    """Downloads one item into folder. Returns the saved file path."""
    def hook(d):
        total = d.get("total_bytes") or d.get("total_bytes_estimate")
        if on_progress and d["status"] == "downloading" and total:
            on_progress(100 * d.get("downloaded_bytes", 0) / total, d.get("eta"))

    opts = dict(BASE_OPTS, format=pick(info, mode, key)[0], windowsfilenames=True, updatetime=False,
                outtmpl=str(Path(folder) / "%(title).100B.%(ext)s"), progress_hooks=[hook])
    if mode == VIDEO:
        opts["merge_output_format"] = "mp4"
    elif key:
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                                   "preferredquality": str(key)}]
    with yt_dlp.YoutubeDL(opts) as ydl:
        result = ydl.extract_info(url, download=True)
    return result["requested_downloads"][0]["filepath"]


def human(size):
    if size <= 0:
        return "unknown"
    value = float(size)
    for unit in ("B", "KB", "MB"):
        if value < 1024:
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.2f} GB"


def short_error(error):
    """Pulls the useful line out of a long yt-dlp error."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", str(error) or "Unknown error")
    lines = [line.strip() for line in text.splitlines() if line.strip()] or ["Unknown error"]
    return next((l for l in reversed(lines) if l.startswith("ERROR")), lines[0])[:220]


# ---------------------------------------------------------------- the flow (terminal)
def choose(title, labels):
    print(f"\n{title}")
    for n, label in enumerate(labels, 1):
        print(f"  {n}. {label}")
    while True:
        answer = input("Choose a number: ").strip()
        if answer.isdigit() and 1 <= int(answer) <= len(labels):
            return int(answer) - 1


def resolve(number, url):
    """Step 2: checks a link; on error asks for another until one works or the user skips."""
    while url:
        try:
            return url, probe(url)
        except Exception as e:
            print(f"  Link {number} has an error: {short_error(e)}")
            url = input("  Paste another link for it, or press Enter to skip: ").strip()
    return None


def ask_folder():
    """Step 5: auto location, or a folder the user types."""
    while True:
        answer = input(f"\nSave to (press Enter for {AUTO_FOLDER}): ").strip().strip('"')
        folder = Path(answer) if answer else AUTO_FOLDER
        try:
            folder.mkdir(parents=True, exist_ok=True)
            return folder
        except OSError as e:
            print(f"  Cannot use that folder: {e}")


def show_progress(percent, eta):
    left = f"  {int(eta)}s left" if eta else ""
    print(f"\r    {percent:5.1f}%{left}        ", end="", flush=True)


def run_once():
    # Step 1: single / multiple, video with audio / audio only
    multiple = choose("How many?", ["Single link", "Multiple links"]) == 1
    mode = (VIDEO, AUDIO)[choose("What to download?", ["Video with audio", "Audio only"])]
    if multiple:
        print("\nPaste the links, one per line. Press Enter on an empty line when done.")
        links = []
        while line := input().strip():
            links += line.split()
    else:
        links = input("\nPaste the video link: ").split()[:1]

    # Step 2: check every link
    items = []
    for number, link in enumerate(links, 1):
        print(f"Checking link {number} of {len(links)}...")
        item = resolve(number, link)
        print(f"  OK: {item[1].get('title')}" if item else f"  Link {number} skipped")
        if item:
            items.append(item)
    if not items:
        print("No valid links to download.")
        return
    infos = [info for _, info in items]

    # Step 3 + 4: qualities, each with the total size
    options = quality_options(infos, mode)
    labels = [f"{label}   ~{human(total)}{'+' if unknown and total else ''}"
              for label, _, total, unknown in options]
    label, key, total, unknown = options[choose(f"Available {mode} quality ({len(items)} file(s)):", labels)]

    print()
    for number, info in enumerate(infos, 1):
        _, size, height = pick(info, mode, key)
        detail = f"{height}p, " if height else ""
        print(f"{number}. {str(info.get('title'))[:60]}\n     {detail}~{human(size)}")
    print(f"Quality: {label}\nTotal size: ~{human(total)}{' + unknown' if unknown and total else ''}")

    # Step 5: where to save
    folder = ask_folder()
    free = shutil.disk_usage(folder).free
    print(f"Free space: {human(free)}")
    if total > free:
        print("WARNING: not enough free space.")
    if input("Start download? (Y/n): ").strip().lower() == "n":
        print("Cancelled.")
        return

    saved = 0
    for number, item in enumerate(items, 1):
        while item:
            url, info = item
            print(f"File {number} of {len(items)}: {info.get('title')}")
            try:
                path = download(url, info, mode, key, folder, show_progress)
                print(f"\r    Saved: {Path(path).name}")
                saved += 1
                break
            except Exception as e:
                # Step 2 again: a link that fails while downloading can be replaced
                print(f"\n  Link {number} has an error: {short_error(e)}")
                item = resolve(number, input("  Paste another link for it, or press Enter to skip: ").strip())
                if not item:
                    print(f"  File {number} skipped")

    # Step 6
    print(f"\nDownload complete: {saved} of {len(items)} file(s) saved in:\n{folder}")


def main():
    sys.stdout.reconfigure(errors="replace")  # titles the Windows console cannot print
    print("YouTube Downloader")
    try:
        while True:
            run_once()
            # Step 7 + 8
            if input("\nDownload another video or audio? (y/N): ").strip().lower() != "y":
                break
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
    print("Bye.")


def _selftest():
    info = {"duration": 100, "formats": [
        {"format_id": "a", "acodec": "mp4a", "vcodec": "none", "ext": "m4a", "abr": 128, "filesize": 1000},
        {"format_id": "v7", "acodec": "none", "vcodec": "avc1", "height": 720, "tbr": 900, "filesize": 5000},
        {"format_id": "v7b", "acodec": "none", "vcodec": "vp9", "height": 720, "tbr": 2000, "filesize": 9000},
        {"format_id": "v3", "acodec": "mp4a", "vcodec": "avc1", "height": 360, "tbr": 500},
    ]}
    assert pick(info, VIDEO, 720) == ("v7+bestaudio[ext=m4a]/v7+bestaudio/best", 6000, 720)  # H.264 wins
    assert pick(info, VIDEO, 480) == ("v3/best", 500 * 125 * 100, 360)   # nearest lower, size from bitrate
    assert pick(info, VIDEO, 144)[2] == 360                              # nothing lower: lowest there is
    assert pick(info, AUDIO, 192) == ("bestaudio/best", 192 * 125 * 100, 0)
    assert pick(info, AUDIO, 0)[1] == 1000
    assert [q[0] for q in quality_options([info], VIDEO)] == ["720p", "360p"]
    assert quality_options([info, {"formats": []}], VIDEO)[0][3]         # one size unknown
    assert human(0) == "unknown" and human(1536) == "1.5 KB"
    assert short_error("x\nERROR: bad link\n") == "ERROR: bad link"
    print("selftest ok")


if __name__ == "__main__":
    _selftest() if "--selftest" in sys.argv else main()
