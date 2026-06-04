#!/usr/bin/env python3
"""Fetch: local Tkinter wrapper for yt-dlp downloads."""

from __future__ import annotations

from collections.abc import Callable
import datetime as dt
import json
import os
from pathlib import Path
import queue
import shlex
import shutil
import subprocess
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


APP_TITLE = "Fetch"
APP_SUBTITLE = "Private media tool"
APP_WELCOME_DETAIL = "Ready to fetch your media"
OUTPUT_MARKER = "FETCH_FINAL_FILE::"
FONT_FAMILY = "DejaVu Sans"
MONO_FAMILY = "DejaVu Sans Mono"

HOME_DIR = Path.home()
APP_DIR = Path(__file__).resolve().parent
ASSETS_DIR = APP_DIR / "assets"
ICON_PATH = ASSETS_DIR / "fetch-icon.png"
DOWNLOAD_DIR = HOME_DIR / "YouTubeDownloads"
DENO_BIN = HOME_DIR / ".deno" / "bin" / "deno"
MEDIA_EXTENSIONS = {
    ".aac",
    ".m4a",
    ".mkv",
    ".mov",
    ".mp3",
    ".mp4",
    ".opus",
    ".wav",
    ".webm",
}

QUALITY_OPTIONS = {
    "Best available": [
        "-f",
        "bestvideo+bestaudio/best",
        "--merge-output-format",
        "mp4",
    ],
    "1080p": [
        "-f",
        "bestvideo[height<=1080]+bestaudio/best[height<=1080]",
        "--merge-output-format",
        "mp4",
    ],
    "720p": [
        "-f",
        "bestvideo[height<=720]+bestaudio/best[height<=720]",
        "--merge-output-format",
        "mp4",
    ],
    "480p": [
        "-f",
        "bestvideo[height<=480]+bestaudio/best[height<=480]",
        "--merge-output-format",
        "mp4",
    ],
    "Audio only": [
        "-f",
        "bestaudio",
        "-x",
        "--audio-format",
        "mp3",
    ],
}

PLAYBACK_FRIENDLY_QUALITY_OPTIONS = {
    "Best available": [
        "-f",
        "bv*[vcodec^=avc1][ext=mp4]+ba[acodec^=mp4a][ext=m4a]/b[ext=mp4]/bv*+ba/b",
        "--merge-output-format",
        "mp4",
    ],
    "1080p": [
        "-f",
        "bv*[height<=1080][vcodec^=avc1][ext=mp4]+ba[acodec^=mp4a][ext=m4a]/b[height<=1080][ext=mp4]/bv*[height<=1080]+ba/b[height<=1080]",
        "--merge-output-format",
        "mp4",
    ],
    "720p": [
        "-f",
        "bv*[height<=720][vcodec^=avc1][ext=mp4]+ba[acodec^=mp4a][ext=m4a]/b[height<=720][ext=mp4]/bv*[height<=720]+ba/b[height<=720]",
        "--merge-output-format",
        "mp4",
    ],
    "480p": [
        "-f",
        "bv*[height<=480][vcodec^=avc1][ext=mp4]+ba[acodec^=mp4a][ext=m4a]/b[height<=480][ext=mp4]/bv*[height<=480]+ba/b[height<=480]",
        "--merge-output-format",
        "mp4",
    ],
}

PLAYBACK_MODE_OPTIONS = ("Fast", "Smart Smooth", "Always Smooth")
SMOOTH_PLAYBACK_MODES = {"Smart Smooth", "Always Smooth"}
PLAYBACK_MODE_NOTES = {
    "Fast": "Fast mode skips FFmpeg and strongly prefers MP4/H.264 + M4A streams.",
    "Smart Smooth": "Recommended. Inspects the final file and only converts when needed.",
    "Always Smooth": "Slowest but most reliable. Always creates a smooth H.264/AAC MP4.",
}
PLAYBACK_MODE_CARD_NOTES = {
    "Fast": "Downloads directly without the extra smooth conversion pass.",
    "Smart Smooth": "Only converts when needed.",
    "Always Smooth": "Always creates a safe playback MP4.",
}
ENCODING_SPEED_OPTIONS = ("Fastest", "Balanced", "Smaller file")
ENCODING_SPEED_PROFILES = {
    "Fastest": {"preset": "ultrafast", "crf": "23"},
    "Balanced": {"preset": "veryfast", "crf": "22"},
    "Smaller file": {"preset": "fast", "crf": "23"},
}
ENGINE_LABELS = {
    "yt-dlp": "yt-dlp",
    "ffmpeg": "FFmpeg",
    "deno": "Deno",
}

INSTALL_HINTS = {
    "yt-dlp": 'python3 -m pip install -U "yt-dlp[default]"',
    "ffmpeg": "sudo apt install -y ffmpeg",
    "ffprobe": "sudo apt install -y ffmpeg",
    "deno": "curl -fsSL https://deno.land/install.sh | sh",
}

COLORS = {
    "bg": "#040a1c",
    "shell": "#030818",
    "sidebar": "#050d25",
    "card": "#0a1335",
    "card_alt": "#08102c",
    "card_soft": "#0f1b46",
    "input": "#070d22",
    "border": "#2f46a3",
    "border_soft": "#162553",
    "line": "#12204c",
    "text": "#f5f7ff",
    "muted": "#c5ccef",
    "muted_soft": "#8e9ac7",
    "accent": "#7a2cff",
    "accent_active": "#9a51ff",
    "accent_2": "#20c9ff",
    "accent_3": "#f037ff",
    "success": "#2ce36b",
    "success_bg": "#0d4423",
    "warning": "#ffc44c",
    "warning_bg": "#503606",
    "danger": "#ff4d73",
    "danger_bg": "#4a1121",
    "button_dark": "#0d1738",
    "button_dark_active": "#16224a",
    "log_bg": "#050d22",
}

STATUS_THEME = {
    "ready": {"fg": "#effff4", "bg": COLORS["success_bg"], "border": COLORS["success"]},
    "working": {"fg": "#e8f7ff", "bg": "#0d4477", "border": COLORS["accent_2"]},
    "success": {"fg": "#effff4", "bg": COLORS["success_bg"], "border": COLORS["success"]},
    "warning": {"fg": "#fff4dd", "bg": COLORS["warning_bg"], "border": COLORS["warning"]},
    "error": {"fg": "#ffe8ee", "bg": COLORS["danger_bg"], "border": COLORS["danger"]},
}


def format_elapsed(seconds: float | None) -> str:
    if not seconds:
        return "00:00"
    total_seconds = max(0, int(round(seconds)))
    minutes, secs = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_frame_rate(raw_value: str | None) -> str:
    if not raw_value:
        return "unknown"
    if "/" not in raw_value:
        return raw_value
    numerator, denominator = raw_value.split("/", 1)
    try:
        numerator_value = float(numerator)
        denominator_value = float(denominator)
        if denominator_value == 0:
            return "unknown"
        return f"{numerator_value / denominator_value:.2f} FPS"
    except ValueError:
        return raw_value


def trim_middle(value: str, limit: int) -> str:
    if len(value) <= limit:
        return value
    edge = max(8, (limit - 3) // 2)
    return f"{value[:edge]}...{value[-edge:]}"


class FetchApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("1520x980")
        self.root.minsize(1280, 860)
        self.root.configure(bg=COLORS["shell"])

        self.log_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.process_lock = threading.Lock()
        self.active_process: subprocess.Popen[str] | None = None
        self.active_task: str | None = None
        self.task_started_at: float | None = None
        self.status_state = "ready"
        self.job_status_state = "ready"
        self.username = os.environ.get("USER") or HOME_DIR.name or "user"
        self.last_final_file: Path | None = None

        self.url_var = tk.StringVar()
        self.quality_var = tk.StringVar(value="Best available")
        self.playlist_var = tk.BooleanVar(value=False)
        self.keep_streams_var = tk.BooleanVar(value=False)
        self.playback_mode_var = tk.StringVar(value="Smart Smooth")
        self.encoding_speed_var = tk.StringVar(value="Fastest")
        self.keep_fetched_file_var = tk.BooleanVar(value=False)
        self.wrap_lines_var = tk.BooleanVar(value=True)
        self.status_var = tk.StringVar(value="Ready")
        self.detail_var = tk.StringVar(value="Waiting for link...")
        self.engine_ready_var = tk.StringVar(value="Engine: Checking")
        self.engine_version_var = tk.StringVar(value="yt-dlp  --")
        self.sidebar_summary_title_var = tk.StringVar(value="Checking tools")
        self.sidebar_summary_note_var = tk.StringVar(value="Running startup checks")
        self.job_title_var = tk.StringVar(value="Waiting for a fetch")
        self.job_status_var = tk.StringVar(value="Idle")
        self.job_quality_var = tk.StringVar(value=self.quality_var.get())
        self.job_playback_var = tk.StringVar(value=self.playback_mode_var.get())
        self.job_speed_var = tk.StringVar(value=self.encoding_speed_var.get())
        self.job_video_codec_var = tk.StringVar(value="--")
        self.job_audio_codec_var = tk.StringVar(value="--")
        self.job_pixel_format_var = tk.StringVar(value="--")
        self.job_resolution_var = tk.StringVar(value="--")
        self.job_frame_rate_var = tk.StringVar(value="--")
        self.job_conversion_var = tk.StringVar(value="Waiting")
        self.final_file_var = tk.StringVar(value="Final file will appear here.")

        self.hero_icon: tk.PhotoImage | None = None
        self.preview_icon: tk.PhotoImage | None = None
        self.window_icon: tk.PhotoImage | None = None
        self.engine_rows: dict[str, dict[str, tk.Label]] = {}
        self.subprocess_env = self.build_subprocess_env()

        self.build_styles()
        self.apply_window_icon()
        self.build_ui()
        self.playback_mode_var.trace_add("write", self.update_playback_mode_ui)
        self.update_playback_mode_ui()
        self.apply_status_badge()
        self.apply_job_status_badge()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self.process_log_queue)
        self.root.after(150, self.run_startup_checks)

    def build_styles(self) -> None:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")

        self.root.option_add("*TCombobox*Listbox.background", COLORS["input"])
        self.root.option_add("*TCombobox*Listbox.foreground", COLORS["text"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", COLORS["accent"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", COLORS["text"])

        style.configure(
            "Fetch.TCombobox",
            font=(FONT_FAMILY, 12, "bold"),
            fieldbackground=COLORS["input"],
            background=COLORS["input"],
            foreground=COLORS["text"],
            bordercolor=COLORS["border"],
            lightcolor=COLORS["border"],
            darkcolor=COLORS["border"],
            arrowcolor=COLORS["text"],
            insertcolor=COLORS["text"],
            padding=(14, 11),
        )
        style.map(
            "Fetch.TCombobox",
            fieldbackground=[
                ("readonly", COLORS["input"]),
                ("disabled", COLORS["card_soft"]),
            ],
            background=[
                ("readonly", COLORS["input"]),
                ("disabled", COLORS["card_soft"]),
            ],
            foreground=[
                ("readonly", COLORS["text"]),
                ("disabled", COLORS["muted_soft"]),
            ],
            arrowcolor=[
                ("readonly", COLORS["text"]),
                ("disabled", COLORS["muted_soft"]),
            ],
        )

        style.configure(
            "Fetch.Vertical.TScrollbar",
            troughcolor=COLORS["log_bg"],
            background=COLORS["border"],
            bordercolor=COLORS["log_bg"],
            arrowcolor=COLORS["text"],
        )

    def apply_window_icon(self) -> None:
        if not ICON_PATH.exists():
            return
        try:
            self.window_icon = tk.PhotoImage(file=str(ICON_PATH))
            self.root.iconphoto(True, self.window_icon)
        except tk.TclError:
            self.window_icon = None

    def load_brand_icon(self, max_size: int) -> tk.PhotoImage | None:
        if not ICON_PATH.exists():
            return None
        try:
            image = tk.PhotoImage(file=str(ICON_PATH))
        except tk.TclError:
            return None

        ratio = max(1, max(image.width(), image.height()) // max_size)
        if ratio > 1:
            image = image.subsample(ratio, ratio)
        return image

    def make_card(
        self,
        parent: tk.Misc,
        *,
        bg: str | None = None,
        border: str | None = None,
        padding: tuple[int, int] = (0, 0),
    ) -> tk.Frame:
        return tk.Frame(
            parent,
            bg=bg or COLORS["card"],
            highlightthickness=1,
            highlightbackground=border or COLORS["border_soft"],
            bd=0,
            padx=padding[0],
            pady=padding[1],
        )

    def build_ui(self) -> None:
        shell = tk.Frame(
            self.root,
            bg=COLORS["shell"],
            highlightthickness=1,
            highlightbackground=COLORS["line"],
            bd=0,
        )
        shell.pack(fill="both", expand=True, padx=6, pady=6)
        shell.grid_rowconfigure(0, weight=1)
        shell.grid_columnconfigure(1, weight=1)

        sidebar = tk.Frame(shell, bg=COLORS["sidebar"], width=264)
        sidebar.grid(row=0, column=0, sticky="ns")
        sidebar.grid_propagate(False)

        content = tk.Frame(shell, bg=COLORS["bg"])
        content.grid(row=0, column=1, sticky="nsew", padx=(16, 16), pady=16)
        content.grid_columnconfigure(0, weight=1)
        content.grid_rowconfigure(3, weight=1)

        self.build_sidebar(sidebar)
        self.build_top_bar(content)
        self.build_hero_panel(content)
        self.build_options_panel(content)
        self.build_bottom_panels(content)
        self.build_footer_panel(content)

    def build_sidebar(self, parent: tk.Misc) -> None:
        self.hero_icon = self.load_brand_icon(108)
        self.preview_icon = self.load_brand_icon(132)

        brand = tk.Frame(parent, bg=COLORS["sidebar"])
        brand.pack(fill="x", padx=22, pady=(28, 18))
        if self.hero_icon is not None:
            tk.Label(brand, image=self.hero_icon, bg=COLORS["sidebar"]).pack(anchor="w")

        tk.Label(
            brand,
            text=APP_TITLE,
            bg=COLORS["sidebar"],
            fg=COLORS["text"],
            font=(FONT_FAMILY, 34, "bold"),
        ).pack(anchor="w", pady=(12, 0))
        tk.Label(
            brand,
            text=APP_SUBTITLE,
            bg=COLORS["sidebar"],
            fg=COLORS["accent_3"],
            font=(FONT_FAMILY, 15),
        ).pack(anchor="w", pady=(4, 0))

        nav = tk.Frame(parent, bg=COLORS["sidebar"])
        nav.pack(fill="x", padx=18, pady=(8, 18))

        self.fetch_nav_button = self.make_button(
            nav,
            text="Fetch Media",
            command=lambda: self.url_entry.focus_set(),
            variant="nav_active",
            anchor="w",
        )
        self.fetch_nav_button.pack(fill="x", pady=(0, 10))

        self.library_nav_button = self.make_button(
            nav,
            text="Library",
            command=self.open_downloads_folder,
            variant="nav",
            anchor="w",
        )
        self.library_nav_button.pack(fill="x", pady=(0, 10))

        self.file_tools_nav_button = self.make_button(
            nav,
            text="File Tools",
            command=self.start_probe,
            variant="nav",
            anchor="w",
        )
        self.file_tools_nav_button.pack(fill="x", pady=(0, 10))

        self.sidebar_settings_button = self.make_button(
            nav,
            text="Settings",
            command=self.show_settings,
            variant="nav",
            anchor="w",
        )
        self.sidebar_settings_button.pack(fill="x")

        tk.Frame(parent, bg=COLORS["line"], height=1).pack(fill="x", padx=24, pady=(0, 18))

        status_card = self.make_card(
            parent,
            bg=COLORS["card_alt"],
            border=COLORS["border_soft"],
            padding=(16, 16),
        )
        status_card.pack(fill="x", padx=18)

        tk.Label(
            status_card,
            text="ENGINE STATUS",
            bg=COLORS["card_alt"],
            fg=COLORS["muted"],
            font=(FONT_FAMILY, 11),
        ).pack(anchor="w", pady=(0, 10))

        for tool, label in ENGINE_LABELS.items():
            row = tk.Frame(status_card, bg=COLORS["card_soft"], padx=10, pady=10)
            row.pack(fill="x", pady=4)
            row.grid_columnconfigure(1, weight=1)

            tk.Label(
                row,
                text=label,
                bg=COLORS["card_soft"],
                fg=COLORS["text"],
                font=(FONT_FAMILY, 12, "bold"),
            ).grid(row=0, column=0, sticky="w")
            version_label = tk.Label(
                row,
                text="Checking",
                bg=COLORS["card_soft"],
                fg=COLORS["muted_soft"],
                font=(FONT_FAMILY, 11),
            )
            version_label.grid(row=0, column=1, sticky="e", padx=(10, 8))
            state_label = tk.Label(
                row,
                text="...",
                bg=COLORS["card_soft"],
                fg=COLORS["muted_soft"],
                font=(FONT_FAMILY, 11, "bold"),
            )
            state_label.grid(row=0, column=2, sticky="e")
            self.engine_rows[tool] = {
                "row": row,
                "version": version_label,
                "state": state_label,
            }

        promo = self.make_card(
            parent,
            bg=COLORS["card_alt"],
            border=COLORS["border_soft"],
            padding=(16, 16),
        )
        promo.pack(side="bottom", fill="x", padx=18, pady=(0, 20))

        promo_art = self.make_card(
            promo,
            bg=COLORS["card_soft"],
            border=COLORS["border_soft"],
            padding=(12, 12),
        )
        promo_art.pack(fill="x")
        if self.hero_icon is not None:
            tk.Label(promo_art, image=self.hero_icon, bg=COLORS["card_soft"]).pack(anchor="center")

        tk.Label(
            promo,
            textvariable=self.sidebar_summary_title_var,
            bg=COLORS["card_alt"],
            fg=COLORS["text"],
            font=(FONT_FAMILY, 17, "bold"),
        ).pack(anchor="w", pady=(14, 4))
        tk.Label(
            promo,
            textvariable=self.sidebar_summary_note_var,
            bg=COLORS["card_alt"],
            fg=COLORS["muted"],
            font=(FONT_FAMILY, 12),
            wraplength=180,
            justify="left",
        ).pack(anchor="w")

        progress_shell = tk.Frame(
            promo,
            bg=COLORS["input"],
            highlightthickness=1,
            highlightbackground=COLORS["border_soft"],
            bd=0,
            height=16,
        )
        progress_shell.pack(fill="x", pady=(18, 0))
        progress_shell.pack_propagate(False)
        tk.Frame(progress_shell, bg=COLORS["accent_3"], width=64).pack(side="left", fill="y")
        tk.Frame(progress_shell, bg=COLORS["accent_2"]).pack(side="left", fill="both", expand=True)

    def build_top_bar(self, parent: tk.Misc) -> None:
        row = tk.Frame(parent, bg=COLORS["bg"])
        row.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        row.grid_columnconfigure(0, weight=1)

        welcome = tk.Frame(row, bg=COLORS["bg"])
        welcome.grid(row=0, column=0, sticky="w")
        tk.Label(
            welcome,
            text=f"Welcome back, {self.username}",
            bg=COLORS["bg"],
            fg=COLORS["text"],
            font=(FONT_FAMILY, 18, "bold"),
        ).pack(anchor="w")
        tk.Label(
            welcome,
            text=APP_WELCOME_DETAIL,
            bg=COLORS["bg"],
            fg=COLORS["muted"],
            font=(FONT_FAMILY, 14),
        ).pack(anchor="w", pady=(4, 0))

        actions = tk.Frame(row, bg=COLORS["bg"])
        actions.grid(row=0, column=1, sticky="e")

        self.engine_badge_frame, self.engine_badge = self.make_badge(
            actions,
            textvariable=self.engine_ready_var,
            bg=STATUS_THEME["ready"]["bg"],
            fg=STATUS_THEME["ready"]["fg"],
            border=STATUS_THEME["ready"]["border"],
            font=(FONT_FAMILY, 12, "bold"),
            padding=(18, 10),
        )
        self.engine_badge_frame.pack(side="left", padx=(0, 12))

        version_frame, _ = self.make_badge(
            actions,
            textvariable=self.engine_version_var,
            bg=COLORS["button_dark"],
            fg=COLORS["text"],
            border=COLORS["accent"],
            font=(FONT_FAMILY, 12, "bold"),
            padding=(18, 10),
        )
        version_frame.pack(side="left", padx=(0, 12))

        self.update_button = self.make_button(
            actions,
            text="Update Engine",
            command=self.start_update,
            variant="outline",
            padx=22,
            pady=12,
        )
        self.update_button.pack(side="left", padx=(0, 12))

        self.settings_button = self.make_button(
            actions,
            text="Settings",
            command=self.show_settings,
            variant="icon",
            padx=18,
            pady=12,
        )
        self.settings_button.pack(side="left")

    def build_hero_panel(self, parent: tk.Misc) -> None:
        card = self.make_card(
            parent,
            bg=COLORS["card"],
            border=COLORS["border"],
            padding=(26, 24),
        )
        card.grid(row=1, column=0, sticky="ew", pady=(0, 16))
        card.grid_columnconfigure(0, weight=1)

        left = tk.Frame(card, bg=COLORS["card"])
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 22))
        left.grid_columnconfigure(0, weight=1)

        title_row = tk.Frame(left, bg=COLORS["card"])
        title_row.grid(row=0, column=0, sticky="w")
        tk.Label(
            title_row,
            text="URL",
            bg=COLORS["accent"],
            fg=COLORS["text"],
            font=(FONT_FAMILY, 11, "bold"),
            padx=14,
            pady=16,
        ).pack(side="left", padx=(0, 14))

        title_copy = tk.Frame(title_row, bg=COLORS["card"])
        title_copy.pack(side="left")
        tk.Label(
            title_copy,
            text="Fetch a video",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT_FAMILY, 24, "bold"),
        ).pack(anchor="w")
        tk.Label(
            title_copy,
            text="Paste YouTube video or playlist link below",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT_FAMILY, 14),
        ).pack(anchor="w", pady=(4, 0))

        url_row = tk.Frame(left, bg=COLORS["card"])
        url_row.grid(row=1, column=0, sticky="ew", pady=(22, 0))
        url_row.grid_columnconfigure(0, weight=1)

        self.url_entry = tk.Entry(
            url_row,
            textvariable=self.url_var,
            bg=COLORS["input"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=COLORS["accent"],
            highlightcolor=COLORS["accent_2"],
            font=(FONT_FAMILY, 17),
            disabledbackground=COLORS["card_soft"],
            disabledforeground=COLORS["muted_soft"],
            readonlybackground=COLORS["input"],
            selectbackground=COLORS["accent"],
            selectforeground=COLORS["text"],
            exportselection=False,
            insertwidth=2,
            width=1,
        )
        self.url_entry.grid(row=0, column=0, sticky="ew")
        self.url_entry.focus_set()
        self.url_entry.configure(justify="left")

        self.paste_button = self.make_button(
            url_row,
            text="Paste",
            command=self.paste_clipboard,
            variant="primary",
            padx=24,
            pady=15,
        )
        self.paste_button.grid(row=0, column=1, padx=(14, 0))

        fetch_shell = self.make_card(
            card,
            bg=COLORS["card_soft"],
            border=COLORS["accent_2"],
            padding=(12, 12),
        )
        fetch_shell.grid(row=0, column=1, sticky="ns")
        self.download_button = tk.Button(
            fetch_shell,
            text="Fetch Now\nStart fetching your media",
            command=self.start_download,
            bg=COLORS["accent"],
            fg=COLORS["text"],
            activebackground=COLORS["accent_active"],
            activeforeground=COLORS["text"],
            highlightthickness=0,
            bd=0,
            relief="flat",
            justify="left",
            padx=26,
            pady=26,
            cursor="hand2",
            font=(FONT_FAMILY, 18, "bold"),
            width=16,
        )
        self.download_button.pack(fill="both", expand=True)

    def build_options_panel(self, parent: tk.Misc) -> None:
        grid = tk.Frame(parent, bg=COLORS["bg"])
        grid.grid(row=2, column=0, sticky="ew", pady=(0, 16))
        for index in range(4):
            grid.grid_columnconfigure(index, weight=1, uniform="option")

        quality_card = self.make_card(grid, bg=COLORS["card"], border=COLORS["border_soft"], padding=(20, 18))
        quality_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        self.build_option_header(quality_card, "Q", "Quality", COLORS["accent_3"])
        self.quality_combo = ttk.Combobox(
            quality_card,
            textvariable=self.quality_var,
            values=list(QUALITY_OPTIONS.keys()),
            state="readonly",
            style="Fetch.TCombobox",
        )
        self.quality_combo.pack(fill="x", pady=(18, 10))
        tk.Label(
            quality_card,
            text="Choose the target output quality.",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT_FAMILY, 12),
            wraplength=220,
            justify="left",
        ).pack(anchor="w")

        playback_card = self.make_card(grid, bg=COLORS["card"], border=COLORS["border_soft"], padding=(20, 18))
        playback_card.grid(row=0, column=1, sticky="nsew", padx=6)
        self.build_option_header(playback_card, "P", "Playback Mode", "#ff8b2a")
        self.playback_mode_combo = ttk.Combobox(
            playback_card,
            textvariable=self.playback_mode_var,
            values=list(PLAYBACK_MODE_OPTIONS),
            state="readonly",
            style="Fetch.TCombobox",
        )
        self.playback_mode_combo.pack(fill="x", pady=(18, 10))
        self.playback_note_label = tk.Label(
            playback_card,
            text=PLAYBACK_MODE_CARD_NOTES[self.playback_mode_var.get()],
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT_FAMILY, 12),
            wraplength=220,
            justify="left",
        )
        self.playback_note_label.pack(anchor="w")
        self.playback_recommended_frame, self.playback_recommended_badge = self.make_badge(
            playback_card,
            text="Recommended",
            bg=COLORS["warning_bg"],
            fg=COLORS["warning"],
            border=COLORS["warning"],
            font=(FONT_FAMILY, 10, "bold"),
            padding=(10, 6),
        )
        self.playback_recommended_frame.pack(anchor="e", pady=(12, 0))

        speed_card = self.make_card(grid, bg=COLORS["card"], border=COLORS["border_soft"], padding=(20, 18))
        speed_card.grid(row=0, column=2, sticky="nsew", padx=6)
        self.build_option_header(speed_card, "S", "Encoding Speed", COLORS["accent_2"])
        self.encoding_speed_combo = ttk.Combobox(
            speed_card,
            textvariable=self.encoding_speed_var,
            values=list(ENCODING_SPEED_OPTIONS),
            state="readonly",
            style="Fetch.TCombobox",
        )
        self.encoding_speed_combo.pack(fill="x", pady=(18, 10))
        self.encoding_speed_note_label = tk.Label(
            speed_card,
            text="Used only when smooth conversion is required.",
            bg=COLORS["card"],
            fg=COLORS["muted"],
            font=(FONT_FAMILY, 12),
            wraplength=220,
            justify="left",
        )
        self.encoding_speed_note_label.pack(anchor="w")
        self.encoding_speed_label = tk.Label(
            speed_card,
            text="Smooth only",
            bg=COLORS["card"],
            fg=COLORS["accent_2"],
            font=(FONT_FAMILY, 11, "bold"),
        )
        self.encoding_speed_label.pack(anchor="e", pady=(12, 0))

        options_card = self.make_card(grid, bg=COLORS["card"], border=COLORS["border_soft"], padding=(20, 18))
        options_card.grid(row=0, column=3, sticky="nsew", padx=(12, 0))
        self.build_option_header(options_card, "O", "Output Options", COLORS["success"])
        self.playlist_check = self.make_checkbutton(
            options_card,
            text="Playlist mode",
            variable=self.playlist_var,
            bg=COLORS["card"],
        )
        self.playlist_check.pack(anchor="w", pady=(18, 10))
        self.keep_streams_check = self.make_checkbutton(
            options_card,
            text="Keep original streams",
            variable=self.keep_streams_var,
            bg=COLORS["card"],
        )
        self.keep_streams_check.pack(anchor="w", pady=10)
        self.keep_fetched_file_check = self.make_checkbutton(
            options_card,
            text="Keep original fetched file",
            variable=self.keep_fetched_file_var,
            bg=COLORS["card"],
        )
        self.keep_fetched_file_check.pack(anchor="w", pady=10)

    def build_option_header(self, parent: tk.Misc, token: str, title: str, accent: str) -> None:
        row = tk.Frame(parent, bg=parent.cget("bg"))
        row.pack(fill="x")
        tk.Label(
            row,
            text=token,
            bg=accent,
            fg=COLORS["text"],
            font=(FONT_FAMILY, 10, "bold"),
            padx=10,
            pady=10,
        ).pack(side="left", padx=(0, 10))
        tk.Label(
            row,
            text=title,
            bg=parent.cget("bg"),
            fg=COLORS["text"],
            font=(FONT_FAMILY, 15, "bold"),
        ).pack(side="left")

    def build_bottom_panels(self, parent: tk.Misc) -> None:
        row = tk.Frame(parent, bg=COLORS["bg"])
        row.grid(row=3, column=0, sticky="nsew", pady=(0, 16))
        row.grid_columnconfigure(0, weight=5, uniform="bottom")
        row.grid_columnconfigure(1, weight=5, uniform="bottom")
        row.grid_rowconfigure(0, weight=1)
        self.build_job_panel(row)
        self.build_log_panel(row)

    def build_job_panel(self, parent: tk.Misc) -> None:
        card = self.make_card(parent, bg=COLORS["card"], border=COLORS["border"], padding=(18, 18))
        card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        card.grid_columnconfigure(0, weight=1)
        tk.Label(
            card,
            text="Current Job",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT_FAMILY, 17, "bold"),
        ).grid(row=0, column=0, sticky="w", pady=(0, 14))

        body = tk.Frame(card, bg=COLORS["card"])
        body.grid(row=1, column=0, sticky="nsew")
        body.grid_columnconfigure(1, weight=1)

        preview = self.make_card(body, bg=COLORS["card_soft"], border=COLORS["border_soft"], padding=(10, 10))
        preview.grid(row=0, column=0, rowspan=2, sticky="nw", padx=(0, 18))
        preview.configure(width=166, height=116)
        preview.grid_propagate(False)
        if self.preview_icon is not None:
            tk.Label(preview, image=self.preview_icon, bg=COLORS["card_soft"]).grid(row=0, column=0, sticky="nsew")
        else:
            tk.Label(
                preview,
                text="Preview",
                bg=COLORS["card_soft"],
                fg=COLORS["muted"],
                font=(FONT_FAMILY, 16, "bold"),
            ).grid(row=0, column=0, sticky="nsew")

        header = tk.Frame(body, bg=COLORS["card"])
        header.grid(row=0, column=1, sticky="ew")
        header.grid_columnconfigure(0, weight=1)
        tk.Label(
            header,
            textvariable=self.job_title_var,
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT_FAMILY, 17, "bold"),
            wraplength=380,
            justify="left",
        ).grid(row=0, column=0, sticky="w")

        chips = tk.Frame(header, bg=COLORS["card"])
        chips.grid(row=1, column=0, sticky="w", pady=(12, 0))
        self.job_status_badge_frame, self.job_status_badge = self.make_badge(
            chips,
            textvariable=self.job_status_var,
            bg=STATUS_THEME["ready"]["bg"],
            fg=STATUS_THEME["ready"]["fg"],
            border=STATUS_THEME["ready"]["border"],
            font=(FONT_FAMILY, 11, "bold"),
            padding=(12, 7),
        )
        self.job_status_badge_frame.pack(side="left", padx=(0, 8))
        self.job_quality_chip = self.make_text_chip(chips, self.job_quality_var, COLORS["accent"], COLORS["text"])
        self.job_quality_chip.pack(side="left", padx=(0, 8))
        self.job_playback_chip = self.make_text_chip(
            chips,
            self.job_playback_var,
            COLORS["button_dark"],
            COLORS["accent_2"],
            border=COLORS["accent_2"],
        )
        self.job_playback_chip.pack(side="left", padx=(0, 8))
        self.job_speed_chip = self.make_text_chip(
            chips,
            self.job_speed_var,
            COLORS["button_dark"],
            COLORS["text"],
            border=COLORS["border_soft"],
        )
        self.job_speed_chip.pack(side="left")

        metrics = tk.Frame(card, bg=COLORS["card"])
        metrics.grid(row=2, column=0, sticky="ew", pady=(18, 0))
        for index in range(3):
            metrics.grid_columnconfigure(index, weight=1, uniform="metric")
        self.build_metric_tile(metrics, 0, 0, "Video codec", self.job_video_codec_var, COLORS["success"])
        self.build_metric_tile(metrics, 0, 1, "Audio codec", self.job_audio_codec_var, COLORS["accent_2"])
        self.build_metric_tile(metrics, 0, 2, "Pixel format", self.job_pixel_format_var, COLORS["success"])
        self.build_metric_tile(metrics, 1, 0, "Frame rate", self.job_frame_rate_var, COLORS["success"])
        self.build_metric_tile(metrics, 1, 1, "Resolution", self.job_resolution_var, COLORS["accent_2"])
        self.build_metric_tile(metrics, 1, 2, "Conversion", self.job_conversion_var, COLORS["success"])

        final_row = tk.Frame(card, bg=COLORS["card_alt"], padx=14, pady=12)
        final_row.grid(row=3, column=0, sticky="ew", pady=(18, 0))
        final_row.grid_columnconfigure(1, weight=1)
        tk.Label(
            final_row,
            text="Final file:",
            bg=COLORS["card_alt"],
            fg=COLORS["text"],
            font=(FONT_FAMILY, 12, "bold"),
        ).grid(row=0, column=0, sticky="w")
        tk.Label(
            final_row,
            textvariable=self.final_file_var,
            bg=COLORS["card_alt"],
            fg=COLORS["muted"],
            font=(FONT_FAMILY, 11),
            justify="left",
        ).grid(row=0, column=1, sticky="ew", padx=(10, 12))
        self.copy_path_button = self.make_button(
            final_row,
            text="Copy Path",
            command=self.copy_final_file_path,
            variant="outline",
            padx=12,
            pady=8,
        )
        self.copy_path_button.grid(row=0, column=2, sticky="e")

    def build_metric_tile(
        self,
        parent: tk.Misc,
        row: int,
        column: int,
        label: str,
        variable: tk.StringVar,
        accent: str,
    ) -> None:
        tile = self.make_card(parent, bg=COLORS["card_alt"], border=COLORS["border_soft"], padding=(14, 12))
        tile.grid(row=row, column=column, sticky="nsew", padx=6, pady=6)
        tk.Label(
            tile,
            text=label,
            bg=COLORS["card_alt"],
            fg=COLORS["muted"],
            font=(FONT_FAMILY, 11),
        ).pack(anchor="w")
        tk.Label(
            tile,
            textvariable=variable,
            bg=COLORS["card_alt"],
            fg=accent,
            font=(FONT_FAMILY, 13, "bold"),
        ).pack(anchor="w", pady=(6, 0))

    def build_log_panel(self, parent: tk.Misc) -> None:
        card = self.make_card(parent, bg=COLORS["card"], border=COLORS["border"], padding=(16, 12))
        card.grid(row=0, column=1, sticky="nsew", padx=(12, 0))
        card.grid_rowconfigure(1, weight=1)
        card.grid_columnconfigure(0, weight=1)

        header = tk.Frame(card, bg=COLORS["card"])
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.grid_columnconfigure(1, weight=1)
        tk.Label(
            header,
            text="Activity",
            bg=COLORS["card"],
            fg=COLORS["text"],
            font=(FONT_FAMILY, 17, "bold"),
        ).grid(row=0, column=0, sticky="w")

        controls = tk.Frame(header, bg=COLORS["card"])
        controls.grid(row=0, column=2, sticky="e")
        self.inspect_button = self.make_button(
            controls,
            text="File Tools",
            command=self.start_probe,
            variant="outline",
            padx=14,
            pady=9,
        )
        self.inspect_button.pack(side="left", padx=(0, 8))
        self.clear_log_button = self.make_button(
            controls,
            text="Clear",
            command=self.clear_log,
            variant="outline",
            padx=14,
            pady=9,
        )
        self.clear_log_button.pack(side="left", padx=(0, 8))
        self.copy_log_button = self.make_button(
            controls,
            text="Copy Log",
            command=self.copy_log,
            variant="outline",
            padx=14,
            pady=9,
        )
        self.copy_log_button.pack(side="left")

        text_shell = self.make_card(card, bg=COLORS["log_bg"], border=COLORS["line"])
        text_shell.grid(row=1, column=0, sticky="nsew")
        text_shell.grid_rowconfigure(0, weight=1)
        text_shell.grid_columnconfigure(0, weight=1)

        self.log_text = tk.Text(
            text_shell,
            bg=COLORS["log_bg"],
            fg="#d6deeb",
            insertbackground=COLORS["text"],
            selectbackground=COLORS["accent"],
            selectforeground=COLORS["text"],
            wrap="word",
            relief="flat",
            bd=0,
            padx=16,
            pady=14,
            font=(MONO_FAMILY, 11),
            state="disabled",
        )
        self.log_text.grid(row=0, column=0, sticky="nsew")
        y_scroll = ttk.Scrollbar(
            text_shell,
            orient="vertical",
            command=self.log_text.yview,
            style="Fetch.Vertical.TScrollbar",
        )
        y_scroll.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=y_scroll.set)
        self.log_text.tag_configure("default", foreground="#d6deeb")
        self.log_text.tag_configure("accent", foreground=COLORS["accent_2"])
        self.log_text.tag_configure("success", foreground=COLORS["success"])
        self.log_text.tag_configure("warning", foreground=COLORS["warning"])
        self.log_text.tag_configure("error", foreground=COLORS["danger"])
        self.log_text.tag_configure("muted", foreground=COLORS["muted"])

    def build_footer_panel(self, parent: tk.Misc) -> None:
        card = self.make_card(parent, bg=COLORS["card_alt"], border=COLORS["border_soft"], padding=(14, 14))
        card.grid(row=4, column=0, sticky="ew")
        card.grid_columnconfigure(1, weight=1)
        self.status_badge_frame, self.status_badge = self.make_badge(
            card,
            textvariable=self.status_var,
            bg=STATUS_THEME["ready"]["bg"],
            fg=STATUS_THEME["ready"]["fg"],
            border=STATUS_THEME["ready"]["border"],
            font=(FONT_FAMILY, 13, "bold"),
            padding=(18, 10),
        )
        self.status_badge_frame.grid(row=0, column=0, sticky="w")
        tk.Label(
            card,
            textvariable=self.detail_var,
            bg=COLORS["card_alt"],
            fg=COLORS["muted"],
            font=(FONT_FAMILY, 13),
            justify="left",
        ).grid(row=0, column=1, sticky="w", padx=(16, 16))
        buttons = tk.Frame(card, bg=COLORS["card_alt"])
        buttons.grid(row=0, column=2, sticky="e")
        self.open_folder_button = self.make_button(
            buttons,
            text="Open Folder",
            command=self.open_downloads_folder,
            variant="outline",
            padx=18,
            pady=10,
        )
        self.open_folder_button.pack(side="left", padx=(0, 10))
        self.more_button = self.make_button(
            buttons,
            text="...",
            command=self.copy_final_file_path,
            variant="icon",
            padx=16,
            pady=10,
        )
        self.more_button.pack(side="left")

    def make_badge(
        self,
        parent: tk.Misc,
        *,
        text: str | None = None,
        textvariable: tk.StringVar | None = None,
        bg: str,
        fg: str,
        border: str,
        font: tuple[str, int, str] | tuple[str, int],
        padding: tuple[int, int],
    ) -> tuple[tk.Frame, tk.Label]:
        frame = tk.Frame(parent, bg=bg, highlightthickness=1, highlightbackground=border, bd=0)
        label = tk.Label(frame, text=text, textvariable=textvariable, bg=bg, fg=fg, font=font)
        label.pack(padx=padding[0], pady=padding[1])
        return frame, label

    def make_text_chip(
        self,
        parent: tk.Misc,
        textvariable: tk.StringVar,
        bg: str,
        fg: str,
        *,
        border: str | None = None,
    ) -> tk.Frame:
        frame, _ = self.make_badge(
            parent,
            textvariable=textvariable,
            bg=bg,
            fg=fg,
            border=border or bg,
            font=(FONT_FAMILY, 10, "bold"),
            padding=(10, 6),
        )
        return frame

    def make_button(
        self,
        parent: tk.Misc,
        *,
        text: str,
        command: Callable[[], None],
        variant: str,
        padx: int = 18,
        pady: int = 12,
        anchor: str = "center",
    ) -> tk.Button:
        if variant == "primary":
            bg = COLORS["accent"]
            border = COLORS["accent_2"]
            active_bg = COLORS["accent_active"]
        elif variant == "nav_active":
            bg = COLORS["accent"]
            border = COLORS["accent_2"]
            active_bg = COLORS["accent_active"]
        elif variant == "nav":
            bg = COLORS["sidebar"]
            border = COLORS["sidebar"]
            active_bg = COLORS["button_dark"]
        elif variant == "icon":
            bg = COLORS["button_dark"]
            border = COLORS["border_soft"]
            active_bg = COLORS["button_dark_active"]
        else:
            bg = COLORS["button_dark"]
            border = COLORS["border_soft"]
            active_bg = COLORS["button_dark_active"]

        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=COLORS["text"],
            activebackground=active_bg,
            activeforeground=COLORS["text"],
            highlightbackground=border,
            highlightcolor=border,
            highlightthickness=1 if variant != "nav" else 0,
            bd=0,
            relief="flat",
            padx=padx,
            pady=pady,
            cursor="hand2",
            font=(FONT_FAMILY, 12, "bold"),
            anchor=anchor,
            disabledforeground=COLORS["muted_soft"],
        )

    def make_checkbutton(
        self,
        parent: tk.Misc,
        *,
        text: str,
        variable: tk.BooleanVar,
        bg: str,
        command: Callable[[], None] | None = None,
    ) -> tk.Checkbutton:
        return tk.Checkbutton(
            parent,
            text=text,
            variable=variable,
            command=command,
            bg=bg,
            fg=COLORS["text"],
            activebackground=bg,
            activeforeground=COLORS["text"],
            selectcolor=bg,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
            font=(FONT_FAMILY, 12),
        )

    def build_subprocess_env(self) -> dict[str, str]:
        env = os.environ.copy()
        deno_bin_dir = str(DENO_BIN.parent)
        existing_path = env.get("PATH", "")
        path_parts = existing_path.split(os.pathsep) if existing_path else []
        if deno_bin_dir not in path_parts:
            env["PATH"] = deno_bin_dir + (os.pathsep + existing_path if existing_path else "")
        return env

    def resolve_command(self, command: str) -> str | None:
        resolved = shutil.which(command, path=self.subprocess_env.get("PATH"))
        if resolved:
            return resolved
        if command == "deno" and DENO_BIN.exists():
            return str(DENO_BIN)
        return None

    def get_tool_version(self, command: str) -> str | None:
        version_commands = {
            "yt-dlp": ["yt-dlp", "--version"],
            "ffmpeg": ["ffmpeg", "-version"],
            "deno": ["deno", "--version"],
        }
        selected_command = version_commands.get(command)
        if selected_command is None:
            return None

        try:
            completed = subprocess.run(
                selected_command,
                capture_output=True,
                text=True,
                env=self.subprocess_env,
                check=False,
            )
        except Exception:
            return None

        output = (completed.stdout or completed.stderr).strip()
        if completed.returncode != 0 or not output:
            return None

        first_line = output.splitlines()[0].strip()
        if command == "ffmpeg":
            parts = first_line.split()
            return parts[2] if len(parts) >= 3 else "Ready"
        if command == "deno":
            parts = first_line.split()
            return parts[1] if len(parts) >= 2 else "Ready"
        return first_line

    def set_engine_row(self, command: str, *, ready: bool, detail: str) -> None:
        row = self.engine_rows.get(command)
        if row is None:
            return

        row["version"].configure(
            text=detail,
            fg=COLORS["text"] if ready else COLORS["muted_soft"],
        )
        row["state"].configure(
            text="OK" if ready else "Fix",
            fg=COLORS["success"] if ready else COLORS["danger"],
        )

    def refresh_engine_status(self, *, log: bool) -> None:
        ready_tools = 0
        yt_dlp_version = "--"

        for command in ("yt-dlp", "ffmpeg", "deno"):
            resolved = self.resolve_command(command)
            ready = resolved is not None
            version = self.get_tool_version(command) if ready else None

            if command == "yt-dlp" and version:
                yt_dlp_version = version

            detail = version if command == "yt-dlp" and version else ("Ready" if ready else "Missing")
            self.set_engine_row(command, ready=ready, detail=detail)

            if ready:
                ready_tools += 1
                if log and resolved is not None:
                    self.append_log(f"OK: {command} found at {resolved}")
                    if version:
                        self.append_log(f"{command} version: {version}")
            else:
                if log:
                    self.append_log(f"WARNING: {command} was not found.")
                    hint = INSTALL_HINTS.get(command)
                    if hint:
                        self.append_log(f"Install with: {hint}")

        ready_all = ready_tools == len(ENGINE_LABELS)
        theme = STATUS_THEME["ready" if ready_all else "warning"]
        self.engine_ready_var.set("Engine: Ready" if ready_all else "Engine: Attention")
        self.engine_version_var.set(f"yt-dlp  {yt_dlp_version}")
        self.engine_badge_frame.configure(bg=theme["bg"], highlightbackground=theme["border"])
        self.engine_badge.configure(bg=theme["bg"], fg=theme["fg"])

        if ready_all:
            self.sidebar_summary_title_var.set("Fetch is ready")
            self.sidebar_summary_note_var.set("All systems operational")
        else:
            self.sidebar_summary_title_var.set("Setup required")
            self.sidebar_summary_note_var.set("Install the missing tools listed above.")

    def build_job_snapshot(
        self,
        *,
        title: str,
        status: str,
        state: str,
        quality: str,
        playback: str,
        speed: str,
        video_codec: str,
        audio_codec: str,
        pixel_format: str,
        resolution: str,
        frame_rate: str,
        conversion: str,
        final_file: str,
        final_file_path: str | None,
    ) -> dict[str, str | None]:
        return {
            "title": title,
            "status": status,
            "state": state,
            "quality": quality,
            "playback": playback,
            "speed": speed,
            "video_codec": video_codec,
            "audio_codec": audio_codec,
            "pixel_format": pixel_format,
            "resolution": resolution,
            "frame_rate": frame_rate,
            "conversion": conversion,
            "final_file": final_file,
            "final_file_path": final_file_path,
        }

    def build_job_snapshot_from_media(
        self,
        *,
        file_path: Path,
        quality: str,
        playback_mode: str,
        encoding_speed: str,
        conversion: str,
        status: str,
        state: str,
        media_details: dict[str, str] | None,
        audio_only: bool = False,
    ) -> dict[str, str | None]:
        details = media_details or {}
        if audio_only:
            video_codec = "Audio only"
            audio_codec = file_path.suffix.lstrip(".") or "audio"
            pixel_format = "N/A"
            resolution = "N/A"
            frame_rate = "N/A"
        else:
            video_codec = details.get("video_codec", "Not inspected")
            audio_codec = details.get("audio_codec", "Not inspected")
            pixel_format = details.get("pixel_format", "Not inspected")
            width = details.get("width")
            height = details.get("height")
            if width and height and width != "unknown" and height != "unknown":
                resolution = f"{width}x{height}"
            else:
                resolution = "Not inspected"
            frame_rate = details.get("frame_rate", "Not inspected")

        speed = encoding_speed if playback_mode in SMOOTH_PLAYBACK_MODES and not audio_only else "N/A"
        return self.build_job_snapshot(
            title=trim_middle(file_path.stem, 44),
            status=status,
            state=state,
            quality=quality,
            playback=playback_mode if not audio_only else "Audio Only",
            speed=speed,
            video_codec=video_codec,
            audio_codec=audio_codec,
            pixel_format=pixel_format,
            resolution=resolution,
            frame_rate=frame_rate,
            conversion=conversion,
            final_file=str(file_path),
            final_file_path=str(file_path),
        )

    def apply_job_snapshot(self, snapshot: dict[str, object]) -> None:
        self.job_title_var.set(str(snapshot.get("title", self.job_title_var.get())))
        self.job_status_var.set(str(snapshot.get("status", self.job_status_var.get())))
        self.job_quality_var.set(str(snapshot.get("quality", self.job_quality_var.get())))
        self.job_playback_var.set(str(snapshot.get("playback", self.job_playback_var.get())))
        self.job_speed_var.set(str(snapshot.get("speed", self.job_speed_var.get())))
        self.job_video_codec_var.set(str(snapshot.get("video_codec", self.job_video_codec_var.get())))
        self.job_audio_codec_var.set(str(snapshot.get("audio_codec", self.job_audio_codec_var.get())))
        self.job_pixel_format_var.set(str(snapshot.get("pixel_format", self.job_pixel_format_var.get())))
        self.job_resolution_var.set(str(snapshot.get("resolution", self.job_resolution_var.get())))
        self.job_frame_rate_var.set(str(snapshot.get("frame_rate", self.job_frame_rate_var.get())))
        self.job_conversion_var.set(str(snapshot.get("conversion", self.job_conversion_var.get())))

        final_file_path = snapshot.get("final_file_path")
        self.last_final_file = Path(str(final_file_path)) if final_file_path else None
        final_display = str(snapshot.get("final_file", "Final file will appear here."))
        self.final_file_var.set(trim_middle(final_display, 86))

        self.job_status_state = str(snapshot.get("state", self.job_status_state))
        self.apply_job_status_badge()

    def queue_job_snapshot(self, snapshot: dict[str, str | None]) -> None:
        self.log_queue.put(("job_snapshot", snapshot))

    def classify_log_line(self, message: str) -> str:
        lower = message.lower()
        if not message.strip():
            return "muted"
        if "error" in lower or "failed" in lower:
            return "error"
        if "warning" in lower:
            return "warning"
        if (
            "success" in lower
            or lower.startswith("final file:")
            or lower.startswith("opened folder:")
            or lower.startswith("ok:")
            or lower.startswith("ready.")
            or lower.startswith("original removed.")
            or lower.startswith("original kept.")
        ):
            return "success"
        if (
            lower.startswith("command:")
            or lower.startswith("starting ")
            or lower.startswith("creating smooth playback mp4")
            or lower.startswith("inspecting media codecs")
            or lower.startswith("detected ")
        ):
            return "accent"
        return "default"

    def append_log(self, message: str) -> None:
        self.log_text.configure(state="normal")
        if message.strip():
            timestamp = dt.datetime.now().strftime("[%H:%M:%S] ")
            line = f"{timestamp}{message.rstrip()}\n"
            tag = self.classify_log_line(message)
            self.log_text.insert("end", line, tag)
        else:
            self.log_text.insert("end", "\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def queue_log(self, message: str) -> None:
        self.log_queue.put(("log", message))

    def process_log_queue(self) -> None:
        while True:
            try:
                item_type, payload = self.log_queue.get_nowait()
            except queue.Empty:
                break

            if item_type == "log" and isinstance(payload, str):
                self.append_log(payload)
            elif item_type == "job_snapshot" and isinstance(payload, dict):
                self.apply_job_snapshot(payload)
            elif item_type == "task_complete" and isinstance(payload, str):
                self.finish_task(payload)

        self.root.after(100, self.process_log_queue)

    def apply_status_badge(self) -> None:
        theme = STATUS_THEME[self.status_state]
        self.status_badge.configure(bg=theme["bg"], fg=theme["fg"])
        self.status_badge_frame.configure(bg=theme["bg"], highlightbackground=theme["border"])

    def apply_job_status_badge(self) -> None:
        theme = STATUS_THEME[self.job_status_state]
        self.job_status_badge.configure(bg=theme["bg"], fg=theme["fg"])
        self.job_status_badge_frame.configure(bg=theme["bg"], highlightbackground=theme["border"])

    def set_status(self, text: str, state: str | None = None) -> None:
        self.status_var.set(text)
        if state is not None:
            self.status_state = state
            self.apply_status_badge()

    def set_detail(self, text: str) -> None:
        self.detail_var.set(text)

    def set_task_state(self, task: str | None) -> None:
        self.active_task = task
        busy = task is not None
        button_state = "disabled" if busy else "normal"
        cursor = "watch" if busy else "hand2"
        self.download_button.configure(state=button_state, cursor=cursor)
        self.update_button.configure(state=button_state, cursor=cursor)
        self.inspect_button.configure(state=button_state, cursor=cursor)
        self.paste_button.configure(state=button_state, cursor=cursor)
        self.quality_combo.configure(state="disabled" if busy else "readonly")
        self.playback_mode_combo.configure(state="disabled" if busy else "readonly")
        self.encoding_speed_combo.configure(
            state="disabled" if busy or not self.should_show_encoding_speed() else "readonly"
        )
        for widget in (
            self.playlist_check,
            self.keep_streams_check,
            self.keep_fetched_file_check,
        ):
            widget.configure(state=button_state, cursor=cursor)

    def should_show_encoding_speed(self) -> bool:
        return self.playback_mode_var.get() in SMOOTH_PLAYBACK_MODES

    def update_playback_mode_ui(self, *_: object) -> None:
        show_encoding_speed = self.should_show_encoding_speed()
        mode = self.playback_mode_var.get()
        self.playback_note_label.configure(
            text=PLAYBACK_MODE_CARD_NOTES.get(mode, PLAYBACK_MODE_CARD_NOTES["Smart Smooth"])
        )
        if mode == "Smart Smooth":
            if not self.playback_recommended_frame.winfo_manager():
                self.playback_recommended_frame.pack(anchor="e", pady=(12, 0))
        else:
            self.playback_recommended_frame.pack_forget()

        self.encoding_speed_label.configure(
            text="Smooth only" if show_encoding_speed else "Disabled in Fast mode",
            fg=COLORS["accent_2"] if show_encoding_speed else COLORS["muted_soft"],
        )
        self.encoding_speed_note_label.configure(
            fg=COLORS["muted"] if show_encoding_speed else COLORS["muted_soft"]
        )

        if hasattr(self, "encoding_speed_combo"):
            self.encoding_speed_combo.configure(
                state="disabled" if self.active_task is not None or not show_encoding_speed else "readonly"
            )

    def run_startup_checks(self) -> None:
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self.append_log(f"Downloads folder: {DOWNLOAD_DIR}")
        self.append_log("Running startup checks...")
        self.refresh_engine_status(log=True)

        ffprobe_path = self.resolve_command("ffprobe")
        if ffprobe_path:
            self.append_log(f"OK: ffprobe found at {ffprobe_path}")
        else:
            self.append_log("WARNING: ffprobe was not found.")
            self.append_log(f"Install with: {INSTALL_HINTS['ffprobe']}")
        if DENO_BIN.exists() and not shutil.which("deno"):
            self.append_log(f"Note: Using fallback Deno path {DENO_BIN}")
        self.append_log("Ready.")

    def is_audio_only_quality(self, quality: str) -> bool:
        return quality == "Audio only"

    def get_output_template(self) -> str:
        if self.playlist_var.get():
            return str(DOWNLOAD_DIR / "%(playlist_title)s" / "%(playlist_index)03d - %(title)s.%(ext)s")
        return str(DOWNLOAD_DIR / "%(title)s.%(ext)s")

    def get_quality_arguments(self, quality: str) -> list[str]:
        if quality in PLAYBACK_FRIENDLY_QUALITY_OPTIONS:
            return PLAYBACK_FRIENDLY_QUALITY_OPTIONS[quality]
        return QUALITY_OPTIONS[quality]

    def build_download_command(self, url: str, *, quality: str) -> list[str]:
        command = [
            "yt-dlp",
            "--newline",
            "--js-runtimes",
            "deno",
            "--ignore-errors",
            "--no-abort-on-error",
            "--yes-playlist" if self.playlist_var.get() else "--no-playlist",
            "--print",
            f"after_move:{OUTPUT_MARKER}%(filepath)s",
        ]
        command.extend(self.get_quality_arguments(quality))
        if self.keep_streams_var.get():
            command.append("-k")
        command.extend(["-o", self.get_output_template(), url])
        return command

    def paste_clipboard(self) -> None:
        try:
            clipboard_text = self.root.clipboard_get().strip()
        except tk.TclError:
            clipboard_text = ""

        if clipboard_text:
            self.url_var.set(clipboard_text)
            self.url_entry.icursor("end")
            self.append_log("Pasted URL from clipboard.")
        else:
            messagebox.showinfo("Clipboard empty", "There is no text in the clipboard.")

    def start_download(self) -> None:
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("Missing URL", "Paste a video or playlist URL first.")
            return

        if self.active_task is not None:
            message = {
                "download": "A fetch operation is already running.",
                "update": "The engine update is already running.",
                "probe": "File inspection is still running.",
            }.get(self.active_task, "Another task is already running.")
            messagebox.showinfo("Task in progress", message)
            return

        quality = self.quality_var.get()
        audio_only = self.is_audio_only_quality(quality)
        playback_mode = self.playback_mode_var.get()
        encoding_speed = self.encoding_speed_var.get()
        keep_original_fetched_file = self.keep_fetched_file_var.get()
        download_started_at = time.time()

        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        command = self.build_download_command(
            url,
            quality=quality,
        )

        self.append_log("")
        self.append_log(f"Starting fetch: {url}")
        self.append_log(f"Selected quality: {quality}")
        self.append_log(f"Playlist mode: {'ON' if self.playlist_var.get() else 'OFF'}")
        self.append_log(f"Keep original streams: {'ON' if self.keep_streams_var.get() else 'OFF'}")
        self.append_log(f"Playback mode: {playback_mode}")
        if playback_mode in SMOOTH_PLAYBACK_MODES:
            self.append_log(f"Encoding speed: {encoding_speed}")
        self.append_log(
            f"Keep original fetched file: {'ON' if keep_original_fetched_file else 'OFF'}"
        )
        self.append_log(f"Command: {shlex.join(command)}")
        self.apply_job_snapshot(
            self.build_job_snapshot(
                title=trim_middle(url, 44),
                status="Fetching",
                state="working",
                quality=quality,
                playback=playback_mode,
                speed=encoding_speed if playback_mode in SMOOTH_PLAYBACK_MODES else "N/A",
                video_codec="Waiting",
                audio_codec="Waiting",
                pixel_format="Waiting",
                resolution="Waiting",
                frame_rate="Waiting",
                conversion="Pending",
                final_file="Final file will appear here.",
                final_file_path=None,
            )
        )
        self.task_started_at = time.monotonic()
        self.set_status("Fetching", "working")
        self.set_detail("Streaming yt-dlp output live. Downloads save into ~/YouTubeDownloads.")
        self.set_task_state("download")

        thread = threading.Thread(
            target=self.download_worker,
            args=(
                command,
                quality,
                audio_only,
                playback_mode,
                encoding_speed,
                keep_original_fetched_file,
                download_started_at,
            ),
            daemon=True,
        )
        thread.start()

    def start_update(self) -> None:
        if self.active_task is not None:
            message = {
                "download": "A fetch operation is already running.",
                "update": "An engine update is already running.",
                "probe": "File inspection is still running.",
            }.get(self.active_task, "Another task is already running.")
            messagebox.showinfo("Task in progress", message)
            return

        self.append_log("")
        self.append_log('Starting engine update: python3 -m pip install -U "yt-dlp[default]"')
        self.task_started_at = time.monotonic()
        self.set_status("Updating Engine", "working")
        self.set_detail("Refreshing yt-dlp in the background.")
        self.set_task_state("update")

        thread = threading.Thread(target=self.update_worker, daemon=True)
        thread.start()

    def start_probe(self) -> None:
        if self.active_task == "probe":
            messagebox.showinfo("Inspection busy", "A file inspection is already running.")
            return
        if self.active_task in {"download", "update"}:
            messagebox.showinfo("Task in progress", "Wait for the current task to finish first.")
            return

        ffprobe_path = self.resolve_command("ffprobe")
        if not ffprobe_path:
            self.append_log("WARNING: ffprobe is not available on this system.")
            messagebox.showerror("ffprobe not found", "Install ffmpeg/ffprobe first.")
            return

        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        selected_file = filedialog.askopenfilename(
            title="Select a downloaded file",
            initialdir=str(DOWNLOAD_DIR),
            filetypes=[
                ("Media files", "*.mp4 *.mkv *.webm *.m4a *.mp3 *.mov"),
                ("All files", "*.*"),
            ],
        )
        if not selected_file:
            return

        command = [ffprobe_path, "-hide_banner", selected_file]
        self.append_log("")
        self.append_log(f"Inspecting file: {selected_file}")
        self.append_log(f"Command: {shlex.join(command)}")
        selected_path = Path(selected_file)
        self.apply_job_snapshot(
            self.build_job_snapshot(
                title=trim_middle(selected_path.stem, 44),
                status="Inspecting",
                state="working",
                quality=self.quality_var.get(),
                playback=self.playback_mode_var.get(),
                speed=self.encoding_speed_var.get()
                if self.playback_mode_var.get() in SMOOTH_PLAYBACK_MODES
                else "N/A",
                video_codec="Inspecting",
                audio_codec="Inspecting",
                pixel_format="Inspecting",
                resolution="Inspecting",
                frame_rate="Inspecting",
                conversion="Inspection only",
                final_file=str(selected_path),
                final_file_path=str(selected_path),
            )
        )
        self.task_started_at = time.monotonic()
        self.set_status("Inspecting File", "working")
        self.set_detail("Running ffprobe on the selected media file.")
        self.set_task_state("probe")

        thread = threading.Thread(
            target=self.probe_worker,
            args=(
                command,
                selected_path,
                self.quality_var.get(),
                self.playback_mode_var.get(),
                self.encoding_speed_var.get(),
            ),
            daemon=True,
        )
        thread.start()

    def stream_process(
        self,
        command: list[str],
        *,
        line_handler: Callable[[str], bool] | None = None,
    ) -> int:
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env=self.subprocess_env,
            )
        except FileNotFoundError as exc:
            self.queue_log(f"ERROR: {exc}")
            return 127
        except Exception as exc:  # pragma: no cover - defensive UI logging
            self.queue_log(f"ERROR: {exc}")
            return 1

        with self.process_lock:
            self.active_process = process

        try:
            if process.stdout is not None:
                for raw_line in process.stdout:
                    line = raw_line.rstrip()
                    if line_handler is not None and line_handler(line):
                        continue
                    self.queue_log(line)
            return process.wait()
        finally:
            with self.process_lock:
                self.active_process = None

    def run_json_command(
        self,
        command: list[str],
        *,
        failure_label: str,
    ) -> dict[str, object] | None:
        try:
            completed = subprocess.run(
                command,
                capture_output=True,
                text=True,
                env=self.subprocess_env,
                check=False,
            )
        except FileNotFoundError as exc:
            self.queue_log(f"ERROR: {exc}")
            return None
        except Exception as exc:  # pragma: no cover - defensive UI logging
            self.queue_log(f"ERROR: {exc}")
            return None

        if completed.returncode != 0:
            self.queue_log(
                f"WARNING: Unable to inspect {failure_label} (exit code {completed.returncode})."
            )
            if completed.stderr.strip():
                self.queue_log(completed.stderr.strip())
            return None

        try:
            return json.loads(completed.stdout or "{}")
        except json.JSONDecodeError:
            self.queue_log(f"WARNING: Unable to parse {failure_label} output.")
            return None

    def find_recent_outputs(self, since_epoch: float) -> list[Path]:
        candidates: list[Path] = []
        if not DOWNLOAD_DIR.exists():
            return candidates

        cutoff = since_epoch - 2
        for file_path in DOWNLOAD_DIR.rglob("*"):
            if not file_path.is_file():
                continue
            if file_path.suffix.lower() not in MEDIA_EXTENSIONS:
                continue
            if file_path.name.endswith(".part"):
                continue
            try:
                if file_path.stat().st_mtime >= cutoff:
                    candidates.append(file_path)
            except OSError:
                continue

        candidates.sort(key=lambda path: path.stat().st_mtime if path.exists() else 0)
        return candidates

    def inspect_media_codecs(self, file_path: Path) -> dict[str, str] | None:
        ffprobe_path = self.resolve_command("ffprobe")
        if not ffprobe_path:
            self.queue_log("WARNING: ffprobe is not available. Treating file as needing smooth conversion.")
            return None

        self.queue_log("Inspecting final media...")

        video_info = self.run_json_command(
            [
                ffprobe_path,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=codec_name,pix_fmt,width,height,avg_frame_rate",
                "-of",
                "json",
                str(file_path),
            ],
            failure_label=f"video stream for {file_path.name}",
        )
        audio_info = self.run_json_command(
            [
                ffprobe_path,
                "-v",
                "error",
                "-select_streams",
                "a:0",
                "-show_entries",
                "stream=codec_name",
                "-of",
                "json",
                str(file_path),
            ],
            failure_label=f"audio stream for {file_path.name}",
        )

        video_streams = video_info.get("streams", []) if video_info else []
        audio_streams = audio_info.get("streams", []) if audio_info else []

        video_stream = video_streams[0] if isinstance(video_streams, list) and video_streams else {}
        audio_stream = audio_streams[0] if isinstance(audio_streams, list) and audio_streams else {}

        details = {
            "video_codec": str(video_stream.get("codec_name", "unknown")),
            "audio_codec": str(audio_stream.get("codec_name", "unknown")),
            "pixel_format": str(video_stream.get("pix_fmt", "unknown")),
            "width": str(video_stream.get("width", "unknown")),
            "height": str(video_stream.get("height", "unknown")),
            "frame_rate": format_frame_rate(str(video_stream.get("avg_frame_rate", "unknown"))),
        }

        self.queue_log(f"Detected video codec: {details['video_codec']}")
        self.queue_log(f"Detected audio codec: {details['audio_codec']}")
        self.queue_log(f"Detected pixel format: {details['pixel_format']}")
        self.queue_log(f"Detected resolution: {details['width']}x{details['height']}")
        self.queue_log(f"Detected frame rate: {details['frame_rate']}")
        return details

    def create_smooth_output_path(self, file_path: Path) -> Path:
        return file_path.with_suffix(".smooth.mp4")

    def create_final_mp4_path(self, file_path: Path) -> Path:
        return file_path if file_path.suffix.lower() == ".mp4" else file_path.with_suffix(".mp4")

    def convert_to_smooth_mp4(
        self,
        file_path: Path,
        *,
        keep_original_fetched_file: bool,
        encoding_speed: str,
    ) -> tuple[bool, Path]:
        ffmpeg_path = self.resolve_command("ffmpeg")
        if not ffmpeg_path:
            self.queue_log("ERROR: ffmpeg is not available.")
            self.queue_log("Smooth conversion failed. Original file kept.")
            return False, file_path

        profile = ENCODING_SPEED_PROFILES.get(encoding_speed, ENCODING_SPEED_PROFILES["Fastest"])

        smooth_output_path = self.create_smooth_output_path(file_path)
        if smooth_output_path.exists():
            try:
                smooth_output_path.unlink()
            except OSError:
                pass

        command = [
            ffmpeg_path,
            "-y",
            "-i",
            str(file_path),
            "-c:v",
            "libx264",
            "-preset",
            profile["preset"],
            "-crf",
            profile["crf"],
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(smooth_output_path),
        ]

        self.queue_log(f"Encoding speed: {encoding_speed}")
        self.queue_log("Creating smooth MP4...")
        self.queue_log(f"Command: {shlex.join(command)}")
        return_code = self.stream_process(command)
        if return_code != 0:
            self.queue_log("Smooth conversion failed. Original file kept.")
            if smooth_output_path.exists():
                try:
                    smooth_output_path.unlink()
                except OSError:
                    pass
            self.queue_log(f"Final file: {file_path}")
            return False, file_path

        self.queue_log("Smooth MP4 ready.")

        if keep_original_fetched_file:
            self.queue_log("Original kept.")
            self.queue_log(f"Final file: {smooth_output_path}")
            return True, smooth_output_path

        final_mp4_path = self.create_final_mp4_path(file_path)
        try:
            if final_mp4_path != file_path:
                smooth_output_path.replace(final_mp4_path)
                if file_path.exists():
                    file_path.unlink()
            else:
                smooth_output_path.replace(final_mp4_path)
            self.queue_log("Original removed.")
            self.queue_log(f"Final file: {final_mp4_path}")
            return True, final_mp4_path
        except OSError as exc:
            self.queue_log(f"WARNING: Unable to finalize smooth MP4 cleanly: {exc}")
            self.queue_log("Original kept.")
            self.queue_log(f"Final file: {smooth_output_path}")
            return True, smooth_output_path

    def is_safe_media_profile(self, media_details: dict[str, str] | None) -> bool:
        if not media_details:
            return False
        return (
            media_details.get("video_codec") == "h264"
            and media_details.get("audio_codec") == "aac"
            and media_details.get("pixel_format") == "yuv420p"
        )

    def post_process_downloads(
        self,
        files: list[Path],
        *,
        quality: str,
        playback_mode: str,
        encoding_speed: str,
        keep_original_fetched_file: bool,
        audio_only: bool,
    ) -> str:
        if audio_only:
            self.queue_log("Audio-only fetch selected. Playback mode settings were skipped.")
            for file_path in files:
                self.queue_log(f"Final file: {file_path}")
                self.queue_job_snapshot(
                    self.build_job_snapshot_from_media(
                        file_path=file_path,
                        quality=quality,
                        playback_mode=playback_mode,
                        encoding_speed=encoding_speed,
                        conversion="Audio only",
                        status="Finished",
                        state="success",
                        media_details=None,
                        audio_only=True,
                    )
                )
            return "download_success"

        if playback_mode == "Fast":
            self.queue_log("Fast mode selected. Skipping media inspection and smooth conversion.")
            for file_path in files:
                self.queue_log(f"Final file: {file_path}")
                self.queue_job_snapshot(
                    self.build_job_snapshot_from_media(
                        file_path=file_path,
                        quality=quality,
                        playback_mode=playback_mode,
                        encoding_speed=encoding_speed,
                        conversion="Fast mode",
                        status="Finished",
                        state="success",
                        media_details=None,
                    )
                )
            return "download_success"

        had_warning = False
        for file_path in files:
            if not file_path.exists():
                self.queue_log(f"WARNING: Final file not found: {file_path}")
                had_warning = True
                continue

            media_details = self.inspect_media_codecs(file_path)
            safe_file = self.is_safe_media_profile(media_details)
            needs_conversion = playback_mode == "Always Smooth" or not safe_file
            self.queue_log(f"Smooth conversion needed: {'Yes' if needs_conversion else 'No'}")

            if not needs_conversion:
                self.queue_log("Skipped conversion because file is already safe.")
                self.queue_log(f"Final file: {file_path}")
                self.queue_job_snapshot(
                    self.build_job_snapshot_from_media(
                        file_path=file_path,
                        quality=quality,
                        playback_mode=playback_mode,
                        encoding_speed=encoding_speed,
                        conversion="Not needed",
                        status="Finished",
                        state="success",
                        media_details=media_details,
                    )
                )
                continue

            conversion_ok, final_path = self.convert_to_smooth_mp4(
                file_path,
                keep_original_fetched_file=keep_original_fetched_file,
                encoding_speed=encoding_speed,
            )
            if conversion_ok:
                converted_details = dict(media_details or {})
                converted_details.update(
                    {
                        "video_codec": "h264",
                        "audio_codec": "aac",
                        "pixel_format": "yuv420p",
                    }
                )
                self.queue_job_snapshot(
                    self.build_job_snapshot_from_media(
                        file_path=final_path,
                        quality=quality,
                        playback_mode=playback_mode,
                        encoding_speed=encoding_speed,
                        conversion="Converted",
                        status="Finished",
                        state="success",
                        media_details=converted_details,
                    )
                )
            else:
                had_warning = True
                self.queue_job_snapshot(
                    self.build_job_snapshot_from_media(
                        file_path=file_path,
                        quality=quality,
                        playback_mode=playback_mode,
                        encoding_speed=encoding_speed,
                        conversion="Warning",
                        status="Warning",
                        state="warning",
                        media_details=media_details,
                    )
                )

        return "download_warning" if had_warning else "download_success"

    def download_worker(
        self,
        command: list[str],
        quality: str,
        audio_only: bool,
        playback_mode: str,
        encoding_speed: str,
        keep_original_fetched_file: bool,
        download_started_at: float,
    ) -> None:
        downloaded_files: list[Path] = []

        def handle_download_line(line: str) -> bool:
            if not line.startswith(OUTPUT_MARKER):
                return False

            file_path = Path(line[len(OUTPUT_MARKER) :].strip())
            if file_path and file_path not in downloaded_files:
                downloaded_files.append(file_path)
            return True

        return_code = self.stream_process(command, line_handler=handle_download_line)
        if return_code != 0:
            self.queue_log(f"Fetch failed with exit code {return_code}.")
            self.log_queue.put(("task_complete", "download_failed"))
            return

        self.queue_log("Fetch completed.")

        final_files = downloaded_files or self.find_recent_outputs(download_started_at)
        if not final_files:
            self.queue_log("WARNING: Could not determine the final output file.")
            self.log_queue.put(("task_complete", "download_warning"))
            return

        result = self.post_process_downloads(
            final_files,
            quality=quality,
            playback_mode=playback_mode,
            encoding_speed=encoding_speed,
            keep_original_fetched_file=keep_original_fetched_file,
            audio_only=audio_only,
        )
        self.log_queue.put(("task_complete", result))

    def update_worker(self) -> None:
        update_command = ["python3", "-m", "pip", "install", "-U", "yt-dlp[default]"]
        self.queue_log(f"Command: {shlex.join(update_command)}")
        update_code = self.stream_process(update_command)
        if update_code == 0:
            self.queue_log("Engine update completed successfully.")
        else:
            self.queue_log(f"Engine update failed with exit code {update_code}.")

        self.queue_log("Checking installed yt-dlp version...")
        version_code = self.stream_process(["yt-dlp", "--version"])
        if version_code != 0:
            self.queue_log(f"Unable to read yt-dlp version (exit code {version_code}).")

        self.log_queue.put(("task_complete", "update_success" if update_code == 0 else "update_failed"))

    def probe_worker(
        self,
        command: list[str],
        selected_path: Path,
        quality: str,
        playback_mode: str,
        encoding_speed: str,
    ) -> None:
        return_code = self.stream_process(command)
        if return_code == 0:
            self.queue_log("File inspection completed successfully.")
            media_details = self.inspect_media_codecs(selected_path)
            self.queue_job_snapshot(
                self.build_job_snapshot_from_media(
                    file_path=selected_path,
                    quality=quality,
                    playback_mode=playback_mode,
                    encoding_speed=encoding_speed,
                    conversion="Inspection only",
                    status="Inspected",
                    state="success",
                    media_details=media_details,
                )
            )
        else:
            self.queue_log(f"File inspection failed with exit code {return_code}.")
        self.log_queue.put(("task_complete", "probe_success" if return_code == 0 else "probe_failed"))

    def finish_task(self, result: str) -> None:
        elapsed = format_elapsed(time.monotonic() - self.task_started_at) if self.task_started_at else "00:00"
        self.task_started_at = None
        self.set_task_state(None)

        if result == "download_success":
            self.set_status("Finished", "success")
            self.set_detail(f"Fetch completed in {elapsed}. Final files are in {DOWNLOAD_DIR}.")
        elif result == "download_warning":
            self.set_status("Finished with Warning", "warning")
            self.set_detail(
                f"Fetch completed in {elapsed}, but one or more videos could not be smoothed. Check the log."
            )
        elif result == "update_success":
            self.set_status("Engine Updated", "success")
            self.set_detail(f"yt-dlp update completed in {elapsed}.")
            self.refresh_engine_status(log=False)
        elif result == "probe_success":
            self.set_status("Inspection Ready", "success")
            self.set_detail(f"ffprobe completed in {elapsed}.")
        else:
            self.job_status_var.set("Failed")
            self.job_status_state = "error"
            self.apply_job_status_badge()
            self.set_status("Failed", "error")
            self.set_detail(f"The last task ended with an error after {elapsed}. Check the activity log.")

    def clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        self.append_log("Log cleared.")

    def copy_log(self) -> None:
        log_contents = self.log_text.get("1.0", "end").strip()
        if not log_contents:
            messagebox.showinfo("Copy log", "There is no log output to copy yet.")
            return

        self.root.clipboard_clear()
        self.root.clipboard_append(log_contents)
        self.append_log("Activity log copied to clipboard.")

    def copy_final_file_path(self) -> None:
        if self.last_final_file is None:
            messagebox.showinfo("Copy path", "There is no final file path available yet.")
            return

        self.root.clipboard_clear()
        self.root.clipboard_append(str(self.last_final_file))
        self.append_log(f"Copied final file path: {self.last_final_file}")

    def update_wrap_mode(self) -> None:
        self.log_text.configure(wrap="word" if self.wrap_lines_var.get() else "none")

    def show_settings(self) -> None:
        messagebox.showinfo(
            "Fetch Settings",
            "\n".join(
                [
                    f"Downloads folder: {DOWNLOAD_DIR}",
                    f"App folder: {APP_DIR}",
                    f"yt-dlp: {self.resolve_command('yt-dlp') or 'Missing'}",
                    f"ffmpeg: {self.resolve_command('ffmpeg') or 'Missing'}",
                    f"deno: {self.resolve_command('deno') or 'Missing'}",
                ]
            ),
        )

    def open_downloads_folder(self) -> None:
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.Popen(
                ["xdg-open", str(DOWNLOAD_DIR)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.append_log(f"Opened folder: {DOWNLOAD_DIR}")
        except FileNotFoundError:
            self.append_log("WARNING: xdg-open is not available on this system.")
            messagebox.showerror("Open folder failed", "xdg-open is not available.")
        except Exception as exc:  # pragma: no cover - defensive UI logging
            self.append_log(f"WARNING: Could not open downloads folder: {exc}")
            messagebox.showerror("Open folder failed", str(exc))

    def on_close(self) -> None:
        if self.active_task is None:
            self.root.destroy()
            return

        should_close = messagebox.askyesno(
            "Quit Fetch",
            "A task is still running. Close the app and stop it?",
        )
        if not should_close:
            return

        with self.process_lock:
            process = self.active_process

        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except Exception:
                pass

        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    app = FetchApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
