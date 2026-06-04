#!/usr/bin/env python3
"""NP — Novis Player: local Tkinter wrapper for yt-dlp downloads."""

from __future__ import annotations

import os
import queue
import shlex
import shutil
import subprocess
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText


APP_TITLE = "NP — Novis Player"
APP_SUBTITLE = "Personal 1080p Video Downloader"
HOME_DIR = Path.home()
DOWNLOAD_DIR = HOME_DIR / "YouTubeDownloads"
DENO_BIN = HOME_DIR / ".deno" / "bin" / "deno"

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

COMPATIBILITY_QUALITY_OPTIONS = {
    "Best available": [
        "-f",
        "bv*[ext=mp4][vcodec^=avc1]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
        "-S",
        "res,ext:mp4:m4a",
        "--merge-output-format",
        "mp4",
    ],
    "1080p": [
        "-f",
        "bv*[height<=1080][ext=mp4][vcodec^=avc1]+ba[ext=m4a]/b[height<=1080][ext=mp4]/bv*[height<=1080]+ba/b[height<=1080]",
        "-S",
        "res,ext:mp4:m4a",
        "--merge-output-format",
        "mp4",
    ],
    "720p": [
        "-f",
        "bv*[height<=720][ext=mp4][vcodec^=avc1]+ba[ext=m4a]/b[height<=720][ext=mp4]/bv*[height<=720]+ba/b[height<=720]",
        "-S",
        "res,ext:mp4:m4a",
        "--merge-output-format",
        "mp4",
    ],
    "480p": [
        "-f",
        "bv*[height<=480][ext=mp4][vcodec^=avc1]+ba[ext=m4a]/b[height<=480][ext=mp4]/bv*[height<=480]+ba/b[height<=480]",
        "-S",
        "res,ext:mp4:m4a",
        "--merge-output-format",
        "mp4",
    ],
}

INSTALL_HINTS = {
    "yt-dlp": 'python3 -m pip install -U "yt-dlp[default]"',
    "ffmpeg": "sudo apt install -y ffmpeg",
    "ffprobe": "sudo apt install -y ffmpeg",
    "deno": "curl -fsSL https://deno.land/install.sh | sh",
}


class NovisPlayerApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(APP_TITLE)
        self.root.geometry("860x620")
        self.root.minsize(760, 540)

        self.log_queue: queue.Queue[tuple[str, str | int | None]] = queue.Queue()
        self.process_lock = threading.Lock()
        self.active_process: subprocess.Popen[str] | None = None
        self.active_task: str | None = None

        self.url_var = tk.StringVar()
        self.quality_var = tk.StringVar(value="Best available")
        self.compatibility_var = tk.BooleanVar(value=True)
        self.playlist_var = tk.BooleanVar(value=False)
        self.keep_streams_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Ready")

        self.subprocess_env = self.build_subprocess_env()

        self.build_ui()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(100, self.process_log_queue)
        self.root.after(150, self.run_startup_checks)

    def build_ui(self) -> None:
        style = ttk.Style()
        if "clam" in style.theme_names():
            style.theme_use("clam")
        style.configure("Title.TLabel", font=("TkDefaultFont", 16, "bold"))
        style.configure("Subtitle.TLabel", foreground="#4a5568")
        style.configure("Note.TLabel", foreground="#4a5568")

        main = ttk.Frame(self.root, padding=16)
        main.grid(row=0, column=0, sticky="nsew")
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        main.columnconfigure(0, weight=1)
        main.rowconfigure(4, weight=1)

        title_frame = ttk.Frame(main)
        title_frame.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        title_frame.columnconfigure(0, weight=1)

        ttk.Label(title_frame, text=APP_TITLE, style="Title.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(title_frame, text=APP_SUBTITLE, style="Subtitle.TLabel").grid(
            row=1, column=0, sticky="w", pady=(4, 0)
        )

        url_frame = ttk.Frame(main)
        url_frame.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        url_frame.columnconfigure(1, weight=1)

        ttk.Label(url_frame, text="YouTube URL").grid(row=0, column=0, sticky="w", padx=(0, 10))
        self.url_entry = ttk.Entry(url_frame, textvariable=self.url_var)
        self.url_entry.grid(row=0, column=1, sticky="ew")
        self.url_entry.focus_set()

        options_frame = ttk.Frame(main)
        options_frame.grid(row=2, column=0, sticky="ew", pady=(0, 10))
        for index in range(5):
            options_frame.columnconfigure(index, weight=1 if index == 1 else 0)

        ttk.Label(options_frame, text="Quality").grid(row=0, column=0, sticky="w", padx=(0, 10))
        self.quality_combo = ttk.Combobox(
            options_frame,
            textvariable=self.quality_var,
            values=list(QUALITY_OPTIONS.keys()),
            state="readonly",
            width=22,
        )
        self.quality_combo.grid(row=0, column=1, sticky="w")

        self.compatibility_check = ttk.Checkbutton(
            options_frame,
            text="Compatibility mode: smoother MP4 playback",
            variable=self.compatibility_var,
        )
        self.compatibility_check.grid(row=0, column=2, sticky="w", padx=(18, 0))

        self.playlist_check = ttk.Checkbutton(
            options_frame,
            text="Playlist mode",
            variable=self.playlist_var,
        )
        self.playlist_check.grid(row=0, column=3, sticky="w", padx=(18, 0))

        self.keep_streams_check = ttk.Checkbutton(
            options_frame,
            text="Keep original streams",
            variable=self.keep_streams_var,
        )
        self.keep_streams_check.grid(row=0, column=4, sticky="w", padx=(18, 0))

        ttk.Label(
            options_frame,
            text="Use compatibility mode if video freezes while audio continues.",
            style="Note.TLabel",
            wraplength=720,
        ).grid(row=1, column=1, columnspan=4, sticky="w", pady=(6, 0))

        button_frame = ttk.Frame(main)
        button_frame.grid(row=3, column=0, sticky="ew", pady=(0, 10))

        self.download_button = ttk.Button(
            button_frame, text="Download", command=self.start_download
        )
        self.download_button.grid(row=0, column=0, padx=(0, 8))

        self.update_button = ttk.Button(
            button_frame, text="Update Downloader", command=self.start_update
        )
        self.update_button.grid(row=0, column=1, padx=(0, 8))

        self.open_folder_button = ttk.Button(
            button_frame, text="Open Downloads Folder", command=self.open_downloads_folder
        )
        self.open_folder_button.grid(row=0, column=2, padx=(0, 8))

        self.codec_info_button = ttk.Button(
            button_frame, text="Show Codec Info", command=self.start_probe
        )
        self.codec_info_button.grid(row=0, column=3, padx=(0, 8))

        self.clear_log_button = ttk.Button(
            button_frame, text="Clear Log", command=self.clear_log
        )
        self.clear_log_button.grid(row=0, column=4)

        log_frame = ttk.Frame(main)
        log_frame.grid(row=4, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_text = ScrolledText(log_frame, wrap="word", height=20, state="disabled")
        self.log_text.grid(row=0, column=0, sticky="nsew")

        status_frame = ttk.Frame(main)
        status_frame.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        status_frame.columnconfigure(0, weight=1)

        ttk.Label(
            status_frame,
            textvariable=self.status_var,
            relief="sunken",
            anchor="w",
            padding=(8, 5),
        ).grid(row=0, column=0, sticky="ew")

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

    def append_log(self, message: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message.rstrip() + "\n")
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
            elif item_type == "task_complete" and isinstance(payload, str):
                self.finish_task(payload)

        self.root.after(100, self.process_log_queue)

    def set_status(self, text: str) -> None:
        self.status_var.set(text)

    def set_task_state(self, task: str | None) -> None:
        self.active_task = task
        busy = task is not None
        self.download_button.configure(state="disabled" if busy else "normal")
        self.update_button.configure(state="disabled" if busy else "normal")
        self.codec_info_button.configure(state="disabled" if busy else "normal")

    def run_startup_checks(self) -> None:
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        self.append_log(f"Downloads folder: {DOWNLOAD_DIR}")
        self.append_log("Running startup checks...")

        for command in ("yt-dlp", "ffmpeg", "ffprobe", "deno"):
            resolved = self.resolve_command(command)
            if resolved:
                self.append_log(f"OK: {command} found at {resolved}")
            else:
                self.append_log(f"WARNING: {command} was not found.")
                hint = INSTALL_HINTS.get(command)
                if hint:
                    self.append_log(f"Install with: {hint}")

        if DENO_BIN.exists() and not shutil.which("deno"):
            self.append_log(f"Note: Using fallback Deno path {DENO_BIN}")

        self.append_log("Ready.")

    def get_output_template(self) -> str:
        if self.playlist_var.get():
            return str(DOWNLOAD_DIR / "%(playlist_title)s" / "%(playlist_index)03d - %(title)s.%(ext)s")
        return str(DOWNLOAD_DIR / "%(title)s.%(ext)s")

    def should_use_compatibility_mode(self) -> bool:
        quality = self.quality_var.get()
        return self.compatibility_var.get() and quality in COMPATIBILITY_QUALITY_OPTIONS

    def get_quality_arguments(self) -> list[str]:
        quality = self.quality_var.get()
        if self.should_use_compatibility_mode():
            return COMPATIBILITY_QUALITY_OPTIONS[quality]
        return QUALITY_OPTIONS[quality]

    def build_download_command(self, url: str) -> list[str]:
        command = [
            "yt-dlp",
            "--js-runtimes",
            "deno",
            "--ignore-errors",
            "--no-abort-on-error",
            "--yes-playlist" if self.playlist_var.get() else "--no-playlist",
        ]
        command.extend(self.get_quality_arguments())
        if self.keep_streams_var.get():
            command.append("-k")
        command.extend(["-o", self.get_output_template(), url])
        return command

    def start_download(self) -> None:
        url = self.url_var.get().strip()
        if not url:
            messagebox.showwarning("Missing URL", "Paste a YouTube video or playlist URL first.")
            return

        if self.active_task is not None:
            message = {
                "download": "A download is already running.",
                "update": "The downloader update is already running.",
                "probe": "Codec info is still being collected.",
            }.get(self.active_task, "Another task is already running.")
            messagebox.showinfo("Task in progress", message)
            return

        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        command = self.build_download_command(url)
        compatibility_enabled = self.should_use_compatibility_mode()

        self.append_log("")
        self.append_log(f"Starting download: {url}")
        self.append_log(
            "Compatibility mode: "
            + ("ON (prefer MP4/H.264 + M4A streams)" if compatibility_enabled else "OFF (current highest-quality format selection)")
        )
        self.append_log(f"Command: {shlex.join(command)}")
        self.set_status("Downloading...")
        self.set_task_state("download")

        thread = threading.Thread(
            target=self.download_worker,
            args=(command,),
            daemon=True,
        )
        thread.start()

    def start_update(self) -> None:
        if self.active_task is not None:
            message = {
                "download": "A download is already running.",
                "update": "An update is already running.",
                "probe": "Codec info is still being collected.",
            }.get(self.active_task, "Another task is already running.")
            messagebox.showinfo("Task in progress", message)
            return

        self.append_log("")
        self.append_log('Starting updater: python3 -m pip install -U "yt-dlp[default]"')
        self.set_status("Updating downloader...")
        self.set_task_state("update")

        thread = threading.Thread(target=self.update_worker, daemon=True)
        thread.start()

    def start_probe(self) -> None:
        if self.active_task == "probe":
            messagebox.showinfo("Codec info busy", "Codec info is already being collected.")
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
        self.set_status("Reading codec info...")
        self.set_task_state("probe")

        thread = threading.Thread(
            target=self.probe_worker,
            args=(command,),
            daemon=True,
        )
        thread.start()

    def stream_process(self, command: list[str]) -> int:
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
                for line in process.stdout:
                    self.queue_log(line.rstrip())
            return process.wait()
        finally:
            with self.process_lock:
                self.active_process = None

    def download_worker(self, command: list[str]) -> None:
        returncode = self.stream_process(command)
        if returncode == 0:
            self.queue_log("Download completed successfully.")
            self.queue_log(f"Saved into: {DOWNLOAD_DIR}")
        else:
            self.queue_log(f"Download failed with exit code {returncode}.")
        self.log_queue.put(("task_complete", "download_success" if returncode == 0 else "download_failed"))

    def update_worker(self) -> None:
        update_command = ["python3", "-m", "pip", "install", "-U", "yt-dlp[default]"]
        self.queue_log(f"Command: {shlex.join(update_command)}")
        update_code = self.stream_process(update_command)
        if update_code == 0:
            self.queue_log("Update command completed successfully.")
        else:
            self.queue_log(f"Update command failed with exit code {update_code}.")

        self.queue_log("Checking installed yt-dlp version...")
        version_code = self.stream_process(["yt-dlp", "--version"])
        if version_code != 0:
            self.queue_log(f"Unable to read yt-dlp version (exit code {version_code}).")

        self.log_queue.put(("task_complete", "update_success" if update_code == 0 else "update_failed"))

    def probe_worker(self, command: list[str]) -> None:
        returncode = self.stream_process(command)
        if returncode == 0:
            self.queue_log("Codec info completed successfully.")
        else:
            self.queue_log(f"Codec info failed with exit code {returncode}.")
        self.log_queue.put(("task_complete", "probe_success" if returncode == 0 else "probe_failed"))

    def finish_task(self, result: str) -> None:
        self.set_task_state(None)
        if result in {"download_success", "update_success"}:
            self.set_status("Finished")
        elif result == "probe_success":
            self.set_status("Codec info ready")
        else:
            self.set_status("Failed")

    def clear_log(self) -> None:
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")
        self.append_log("Log cleared.")

    def open_downloads_folder(self) -> None:
        DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.Popen(["xdg-open", str(DOWNLOAD_DIR)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
            "Quit NP — Novis Player",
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
    app = NovisPlayerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
