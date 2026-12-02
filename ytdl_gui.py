"""Window for the ytdl.py downloader. Run: python ytdl_gui.py"""
import ctypes
import os
import queue
import shutil
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, simpledialog, ttk

import sv_ttk
from yt_dlp.utils import DownloadCancelled

import ytdl

APP = "YouTube Downloader"
# Inside the .exe, bundled files are unpacked to sys._MEIPASS
ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
LOGO, TERMS = ASSETS / "druminaa_logo.svg", ASSETS / "TERMS.md"
# Colours sv_ttk does not cover (text boxes, hints, log). Every text colour keeps WCAG AA contrast.
PALETTE = {
    "light": dict(fg="#1c1c1c", field="#ffffff", border="#d4d4d4", accent="#005fb8",
                  muted="#5c5c5c", good="#0f7b0f", bad="#c42b1c"),
    "dark": dict(fg="#fafafa", field="#2b2b2b", border="#454545", accent="#57c8ff",
                 muted="#ababab", good="#6ccb5f", bad="#ff99a4"),
}
# sv_ttk sizes its fonts in pixels; points make them follow Windows display scaling
FONT_POINTS = {"SunValleyCaptionFont": 9, "SunValleyBodyFont": 10, "SunValleyBodyStrongFont": 10,
               "SunValleyBodyLargeFont": 12, "SunValleySubtitleFont": 15, "SunValleyTitleFont": 20}


def system_theme():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
    except (ImportError, OSError):
        return "light"


def title_bar(win, dark):
    """Windows draws the title bar; ask it for the dark one (Windows 10 20H1+)."""
    try:
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        value = ctypes.c_int(int(dark))
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
    except (AttributeError, OSError):
        pass


def fix_fonts(root):
    for name, points in FONT_POINTS.items():
        f = tkfont.nametofont(name, root=root)
        f.configure(size=points)
        if "Variable" not in f.actual("family"):
            # Windows 10 has no Segoe UI Variable
            f.configure(family="Segoe UI Semibold" if "Strong" in name or "Title" in name
                        or "Subtitle" in name else "Segoe UI")


def logo(root, points):
    """The logo at a size in points, so it follows display scaling (Tk 9 reads SVG natively)."""
    px = round(points * float(root.tk.call("tk", "scaling")))
    return tk.PhotoImage(master=root, file=LOGO, format=f"svg -scaletoheight {px}")


def card(parent, title):
    """A rounded bordered panel with a heading (frame.heading)."""
    frame = ttk.Frame(parent, style="Card.TFrame", padding=(18, 14))
    frame.pack(fill="x", pady=(0, 12))
    frame.heading = ttk.Label(frame, text=title, style="Section.TLabel")
    frame.heading.pack(anchor="w", pady=(0, 10))
    return frame


def text_box(parent, height):
    box = tk.Text(parent, height=height, width=60, font="SunValleyBodyFont", relief="flat",
                  padx=10, pady=8, highlightthickness=1, wrap="word")
    # Tab moves to the next control instead of typing a tab character
    box.bind("<Tab>", lambda e: (e.widget.tk_focusNext().focus_set(), "break")[1])
    box.bind("<Shift-Tab>", lambda e: (e.widget.tk_focusPrev().focus_set(), "break")[1])
    return box


def clock(seconds):
    minutes, seconds = divmod(int(seconds), 60)
    return f"{minutes}:{seconds:02d}"


class App:
    def __init__(self, root):
        self.root = root
        root.title(APP)
        root.minsize(680, 0)
        # True: every dialog window gets the logo too
        root.iconphoto(True, *(tk.PhotoImage(master=root, file=LOGO, format=f"svg -scaletoheight {px}")
                               for px in (256, 48, 32, 16)))
        self.dark = tk.BooleanVar(value=system_theme() == "dark")
        sv_ttk.set_theme("dark" if self.dark.get() else "light", root)
        fix_fonts(root)
        self.mode = tk.StringVar(value=ytdl.VIDEO)
        self.folder = tk.StringVar(value=str(ytdl.AUTO_FOLDER))
        self.cancelled = threading.Event()
        self.agreed = tk.BooleanVar(value=False)

        main = ttk.Frame(root, padding=(28, 22, 28, 18))
        main.pack(fill="both", expand=True)
        header = ttk.Frame(main)
        header.pack(fill="x")
        self.logo = logo(root, 24)  # kept on self: Tk drops images nothing in Python references
        ttk.Label(header, image=self.logo).pack(side="left", padx=(0, 12))
        ttk.Label(header, text=APP, style="Title.TLabel").pack(side="left")
        ttk.Checkbutton(header, text="Dark mode", style="Switch.TCheckbutton", variable=self.dark,
                        command=self.apply_theme).pack(side="right")
        ttk.Label(main, text="Paste one or more links, choose a format, and download.",
                  style="Muted.TLabel").pack(anchor="w", pady=(2, 18))

        # 1: links (one or many, the count decides)
        box = card(main, "1   Links")
        self.links = text_box(box, 4)
        self.links.pack(fill="x")
        self.links.bind("<KeyRelease>", self.update_count)
        self.links.bind("<Control-Return>", self.shortcut_start)
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(10, 0))
        self.count_label = ttk.Label(row, style="Muted.TLabel")
        self.count_label.pack(side="left")
        ttk.Button(row, text="Clear", command=self.clear_links).pack(side="right")
        ttk.Button(row, text="Paste", command=self.paste).pack(side="right", padx=8)

        # 2: video with audio / audio only, drawn as a segmented switch
        box = card(main, "2   Format")
        row = ttk.Frame(box)
        row.pack(fill="x")
        for text, value in (("Video with audio  (MP4)", ytdl.VIDEO), ("Audio only  (MP3 / M4A)", ytdl.AUDIO)):
            ttk.Radiobutton(row, text=text, variable=self.mode, value=value,
                            style="Toggle.TButton").pack(side="left", fill="x", expand=True, padx=(0, 6))

        # 3: auto location, or a folder the user picks
        box = card(main, "3   Save to")
        row = ttk.Frame(box)
        row.pack(fill="x")
        ttk.Button(row, text="Browse…", command=self.browse).pack(side="right", padx=(8, 0))
        ttk.Entry(row, textvariable=self.folder).pack(side="left", fill="x", expand=True)

        row = ttk.Frame(main)
        row.pack(fill="x", pady=(2, 10))
        self.agree_box = ttk.Checkbutton(row, text="I agree to the Terms and Conditions",
                                         variable=self.agreed)
        self.agree_box.pack(side="left")
        ttk.Button(row, text="Read terms", command=self.show_terms).pack(side="left", padx=(10, 0))

        row = ttk.Frame(main)
        row.pack(fill="x", pady=(0, 4))
        self.cancel_button = ttk.Button(row, text="Cancel", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="right", padx=(8, 0), ipady=4)
        self.start_button = ttk.Button(row, text="Check links and continue", style="Accent.TButton",
                                       command=self.start)
        self.start_button.pack(side="left", fill="x", expand=True, ipady=4)
        ttk.Label(main, text="Ctrl+Enter to start   ·   Esc to cancel", style="Muted.TLabel").pack(
            anchor="e", pady=(0, 14))

        box = card(main, "Progress")
        box.pack_configure(fill="both", expand=True)
        row = ttk.Frame(box)
        row.pack(fill="x")
        self.percent_label = ttk.Label(row, style="Big.TLabel")
        self.percent_label.pack(side="right", anchor="n", padx=(12, 0))
        self.status_label = ttk.Label(row, text="Ready.", justify="left")
        self.status_label.pack(side="left", fill="x", expand=True)
        self.status_label.bind("<Configure>", lambda e: e.widget.configure(wraplength=e.width))
        self.bar = ttk.Progressbar(box, maximum=100)
        self.bar.pack(fill="x", pady=(8, 10))
        self.log_box = text_box(box, 5)
        self.log_box.configure(state="disabled", takefocus=0)
        self.log_box.pack(fill="both", expand=True)

        root.bind("<Control-Return>", self.shortcut_start)
        root.bind("<Escape>", lambda _e: self.cancel() if self.busy() else None)
        self.apply_theme()
        self.update_count()
        self.links.focus_set()

    # ------------------------------------------------------------ main-thread UI
    def apply_theme(self):
        name = "dark" if self.dark.get() else "light"
        sv_ttk.set_theme(name, self.root)
        c = PALETTE[name]
        s = ttk.Style(self.root)  # these are per theme, so they are set again after each switch
        s.configure("Title.TLabel", font="SunValleyTitleFont")
        s.configure("Heading.TLabel", font="SunValleySubtitleFont")
        s.configure("Section.TLabel", font="SunValleyBodyStrongFont")
        s.configure("Big.TLabel", font="SunValleySubtitleFont", foreground=c["accent"])
        s.configure("Muted.TLabel", foreground=c["muted"])
        s.configure("Bad.TLabel", foreground=c["bad"], font="SunValleyBodyStrongFont")
        row = tkfont.nametofont("SunValleyBodyFont").metrics("linespace") + 14
        s.configure("Treeview", rowheight=row)
        for box in (self.links, self.log_box):
            self.color_text(box)
        self.log_box.tag_configure("good", foreground=c["good"])
        self.log_box.tag_configure("bad", foreground=c["bad"])
        title_bar(self.root, name == "dark")

    def color_text(self, box):
        c = PALETTE["dark" if self.dark.get() else "light"]
        box.configure(bg=c["field"], fg=c["fg"], insertbackground=c["fg"],
                      highlightbackground=c["border"], highlightcolor=c["accent"],
                      selectbackground=c["accent"], selectforeground=c["field"])

    def update_count(self, _event=None):
        links = self.links.get("1.0", "end").split()
        n, dup = len(set(links)), len(links) - len(set(links))
        self.count_label["text"] = (
            "No link yet. Copy one from your browser, then press Paste." if not n
            else f"{n} link{'s' if n != 1 else ''} ready"
            + (f"   ·   {dup} duplicate{'s' if dup != 1 else ''} will be skipped" if dup else ""))

    def paste(self):
        try:
            pasted = self.root.clipboard_get().split()
        except tk.TclError:  # clipboard empty or not text
            return
        existing = self.links.get("1.0", "end").split()
        new = [link for link in dict.fromkeys(pasted) if link not in existing]
        if new:
            self.links.insert("end", ("\n" if existing else "") + "\n".join(new))
        self.update_count()
        if len(new) < len(pasted):
            skipped = len(pasted) - len(new)
            self.count_label["text"] += f"   ·   {skipped} already in the list, not added"

    def clear_links(self):
        self.links.delete("1.0", "end")
        self.update_count()
        self.links.focus_set()

    def browse(self):
        chosen = filedialog.askdirectory(initialdir=self.folder.get())
        if chosen:
            self.folder.set(chosen)

    def busy(self):
        return str(self.start_button["state"]) == "disabled"

    def set_busy(self, busy):
        self.start_button["state"] = "disabled" if busy else "normal"
        self.cancel_button["state"] = "normal" if busy else "disabled"

    def set_status(self, text, percent=None):
        self.status_label["text"] = text
        if percent is not None:
            self.bar["value"] = percent
            self.percent_label["text"] = f"{int(percent)}%" if percent else ""

    def add_log(self, line, tag=None):
        self.log_box["state"] = "normal"
        self.log_box.insert("end", line + "\n", tag)
        self.log_box.see("end")
        self.log_box["state"] = "disabled"

    def clear(self):
        self.clear_links()
        self.log_box["state"] = "normal"
        self.log_box.delete("1.0", "end")
        self.log_box["state"] = "disabled"
        self.set_status("Ready.", 0)

    def shortcut_start(self, _event=None):
        self.start()
        return "break"  # no newline in the links box

    def start(self):
        if self.busy():
            return
        links = list(dict.fromkeys(self.links.get("1.0", "end").split()))  # same link once, order kept
        if not links:
            self.set_status("Paste at least one link first.")
            self.links.focus_set()
            return
        if not self.agreed.get():
            self.set_status("Tick \"I agree to the Terms and Conditions\" before downloading.")
            self.agree_box.focus_set()
            return
        folder = Path(self.folder.get().strip() or ytdl.AUTO_FOLDER)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            messagebox.showerror(APP, f"Cannot use that folder:\n{e}\n\nChoose another with Browse.")
            return
        self.cancelled.clear()
        self.set_busy(True)
        threading.Thread(target=self.run, args=(links, self.mode.get(), folder), daemon=True).start()

    def cancel(self):
        self.cancelled.set()
        self.set_status("Cancelling...")

    # ------------------------------------------------------------ dialogs
    def modal(self, title, heading, note=""):
        win = tk.Toplevel(self.root, padx=26, pady=22)
        win.title(title)
        win.transient(self.root)
        win.resizable(False, False)
        ttk.Label(win, text=heading, style="Heading.TLabel").pack(anchor="w")
        if note:
            ttk.Label(win, text=note, style="Muted.TLabel", wraplength=480, justify="left").pack(
                anchor="w", pady=(4, 14))
        return win

    def run_modal(self, win, buttons, focus=None):
        """Adds buttons [(text, value, is_main)], waits, returns the value clicked.
        Enter = main button, Esc or closing the window = None. A callable value is called first."""
        result = [None]

        def close(value):
            result[0] = value() if callable(value) else value
            win.destroy()

        row = ttk.Frame(win)
        row.pack(fill="x", pady=(18, 0))
        for text, value, is_main in reversed(buttons):
            button = ttk.Button(row, text=text, style="Accent.TButton" if is_main else "TButton",
                                command=lambda v=value: close(v))
            button.pack(side="right", padx=(8, 0), ipadx=8)
            if is_main:
                win.bind("<Return>", lambda _e, v=value: close(v))
                focus = focus or button
        win.bind("<Escape>", lambda _e: close(None))
        win.protocol("WM_DELETE_WINDOW", lambda: close(None))

        title_bar(win, self.dark.get())
        win.update_idletasks()  # centre over the main window
        x = self.root.winfo_rootx() + (self.root.winfo_width() - win.winfo_reqwidth()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - win.winfo_reqheight()) // 3
        win.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        win.grab_set()
        focus.focus_set()
        self.root.wait_window(win)
        return result[0]

    def show_terms(self):
        """The terms, read-only and scrollable. "I agree" ticks the checkbox."""
        win = self.modal("Terms and Conditions", "Terms and Conditions")
        frame = ttk.Frame(win)
        frame.pack(fill="both", expand=True, pady=(10, 0))
        box = text_box(frame, 18)
        bar = ttk.Scrollbar(frame, command=box.yview)
        box.configure(yscrollcommand=bar.set, width=72)
        self.color_text(box)
        text = TERMS.read_text(encoding="utf-8").split("\n", 1)[1]  # title is already the heading
        box.insert("1.0", "\n".join(line.lstrip("# ") for line in text.strip().splitlines()))
        box.configure(state="disabled")  # still focusable, so the arrow keys scroll it
        bar.pack(side="right", fill="y")
        box.pack(side="left", fill="both", expand=True)
        if self.run_modal(win, [("Close", False, False), ("I agree", True, True)]):
            self.agreed.set(True)

    def ask_quality(self, options, mode, count):
        """The qualities, each with its total size. Returns one option or None."""
        win = self.modal("Choose quality", f"Choose {mode} quality",
                         f"Sizes are the total for {count} file(s). A + means some sizes are unknown.")
        tree = ttk.Treeview(win, columns=("quality", "size"), show="headings", selectmode="browse",
                            height=min(len(options), 10))
        tree.heading("quality", text="Quality", anchor="w")
        tree.heading("size", text="Total size", anchor="e")
        tree.column("quality", width=300, anchor="w")
        tree.column("size", width=150, anchor="e")
        for index, (label, _, total, unknown) in enumerate(options):
            size = f"~{ytdl.human(total)}{'+' if unknown and total else ''}"
            tree.insert("", "end", iid=str(index), values=(label, size))
        tree.selection_set("0")
        tree.focus("0")
        tree.pack(fill="x")
        tree.bind("<Double-Button-1>", lambda _e: win.event_generate("<Return>"))
        ttk.Label(win, text="Use the arrow keys, then press Enter.", style="Muted.TLabel").pack(
            anchor="w", pady=(8, 0))
        chosen = lambda: options[int((tree.selection() or ("0",))[0])]
        return self.run_modal(win, [("Cancel", None, False), ("Continue", chosen, True)], focus=tree)

    def ask_confirm(self, rows, facts, warning):
        """The summary: every file with its size, then the totals. Returns True to download."""
        win = self.modal("Ready to download", "Ready to download", "Check the list, then press Download.")
        tree = ttk.Treeview(win, columns=("n", "title", "quality", "size"), show="headings",
                            selectmode="none", height=min(len(rows), 8))
        for column, text, width, anchor in (("n", "#", 44, "center"), ("title", "Title", 340, "w"),
                                            ("quality", "Quality", 130, "w"), ("size", "Size", 100, "e")):
            tree.heading(column, text=text, anchor=anchor)
            tree.column(column, width=width, anchor=anchor, stretch=column == "title")
        for row in rows:
            tree.insert("", "end", values=row)
        tree.pack(fill="x")

        grid = ttk.Frame(win, style="Card.TFrame", padding=(16, 12))
        grid.pack(fill="x", pady=(14, 0))
        for r, (name, value) in enumerate(facts):
            ttk.Label(grid, text=name, style="Muted.TLabel").grid(row=r, column=0, sticky="w", padx=(0, 20))
            ttk.Label(grid, text=value, style="Section.TLabel", wraplength=460).grid(
                row=r, column=1, sticky="w", pady=2)
        if warning:
            ttk.Label(win, text=warning, style="Bad.TLabel", wraplength=580).pack(anchor="w", pady=(10, 0))
        return self.run_modal(win, [("Back", False, False), ("Download", True, True)])

    def finished(self, saved, total, folder):
        """Complete message, then: open folder, download more, or exit."""
        self.set_status(f"Done: {saved} of {total} file(s) saved.", 100)
        heading = "Download complete" if saved else "Nothing was saved"
        win = self.modal(heading, heading, f"{saved} of {total} file(s) saved in:\n{folder}")
        if saved:
            ttk.Button(win, text="Open folder", command=lambda: os.startfile(folder)).pack(anchor="w")
        again = self.run_modal(win, [("Exit", False, False), ("Download more", True, True)])
        if again:
            self.clear()
        elif again is False:
            self.root.destroy()

    # ------------------------------------------------------------ worker thread
    def ui(self, fn):
        """Runs fn on the main thread (tkinter is not thread-safe) and returns its result."""
        box = queue.Queue(1)
        self.root.after(0, lambda: box.put(fn()))
        return box.get()

    def status(self, text, percent=None):
        self.root.after(0, self.set_status, text, percent)

    def log(self, line, tag=None):
        self.root.after(0, self.add_log, line, tag)

    def check_cancel(self):
        if self.cancelled.is_set():
            raise DownloadCancelled()

    def ask_replacement(self, number, url, error):
        answer = self.ui(lambda: simpledialog.askstring(
            f"Link {number} did not work",
            f"{url}\n\n{error}\n\nPaste another link for it, or press Cancel to skip it.",
            parent=self.root))
        return (answer or "").strip()

    def resolve(self, number, url):
        """Checks a link; on error asks for another until one works or the user skips."""
        while url:
            self.check_cancel()
            try:
                return url, ytdl.probe(url)
            except Exception as e:
                url = self.ask_replacement(number, url, ytdl.short_error(e))
        return None

    def run(self, links, mode, folder):
        try:
            self.flow(links, mode, folder)
        except DownloadCancelled:
            self.status("Cancelled.")
        except Exception as e:
            self.status(f"Something went wrong: {ytdl.short_error(e)}")
        finally:
            self.root.after(0, self.set_busy, False)

    def flow(self, links, mode, folder):
        items, seen = [], {}  # seen: video id -> link number
        for number, link in enumerate(links, 1):
            self.status(f"Checking link {number} of {len(links)}...", 100 * (number - 1) / len(links))
            item = self.resolve(number, link)
            # Different links can point to the same video (youtu.be/x, watch?v=x&t=10)
            video_id = item and item[1].get("id")
            if video_id in seen:
                self.log(f"✗ Link {number} skipped: same video as link {seen[video_id]}", "bad")
                continue
            if item:
                seen[video_id] = number
                self.log(f"✓ Link {number} OK: {item[1].get('title')}", "good")
                items.append(item)
            else:
                self.log(f"✗ Link {number} skipped", "bad")
        if not items:
            self.status("No working links to download.", 0)
            return
        infos = [info for _, info in items]

        self.status("Choose a quality.", 0)
        options = ytdl.quality_options(infos, mode)
        choice = self.ui(lambda: self.ask_quality(options, mode, len(items)))
        if choice is None:
            raise DownloadCancelled()
        label, key, total, unknown = choice

        rows = []
        for number, info in enumerate(infos, 1):
            _, size, height = ytdl.pick(info, mode, key)
            rows.append((number, info.get("title") or "Untitled", f"{height}p" if height else label,
                         f"~{ytdl.human(size)}"))
        free = shutil.disk_usage(folder).free
        facts = [("Files", str(len(items))), ("Quality", label),
                 ("Total size", f"~{ytdl.human(total)}{' + unknown' if unknown and total else ''}"),
                 ("Free space", ytdl.human(free)), ("Save to", str(folder))]
        warning = ("Not enough free space in this folder. Free some space or choose another folder."
                   if total > free else "")
        if not self.ui(lambda: self.ask_confirm(rows, facts, warning)):
            raise DownloadCancelled()

        saved = 0
        for number, item in enumerate(items, 1):
            while item:
                self.check_cancel()
                url, info = item
                title = f"File {number} of {len(items)}: {info.get('title')}"
                self.status(title, 0)

                def on_progress(percent, eta, title=title):
                    self.check_cancel()
                    self.status(f"{title}\n{clock(eta)} left" if eta else title, percent)

                try:
                    path = ytdl.download(url, info, mode, key, folder, on_progress)
                    self.log(f"✓ Saved: {Path(path).name}", "good")
                    saved += 1
                    break
                except DownloadCancelled:
                    raise
                except Exception as e:
                    # A link that fails while downloading can be replaced
                    item = self.resolve(number, self.ask_replacement(number, url, ytdl.short_error(e)))
                    if not item:
                        self.log(f"✗ File {number} skipped", "bad")

        self.ui(lambda: self.finished(saved, len(items), folder))


if __name__ == "__main__":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp text on scaled Windows displays
        # Own taskbar entry, so it shows the logo instead of Python's icon
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Druminaa.YouTubeDownloader")
    except (AttributeError, OSError):
        pass
    window = tk.Tk()
    App(window)
    window.mainloop()
