Fetch
=====

1. Install or update Fetch
   Open a terminal in the folder that contains this bundle and run:

   bash setup.sh

   The setup script copies the app into:

   ~/Fetch

   It also installs the application menu launcher and a desktop shortcut.

2. How to open the app
   After setup completes, open Fetch from the Linux applications menu.
   You can also double-click:

   ~/Desktop/Fetch.desktop

   If GNOME blocks the launcher the first time, right-click Fetch.desktop and choose:

   "Allow Launching"

3. What is inside ~/Fetch
   The installed folder contains:

   fetch.py
   setup.sh
   fetch.desktop
   README.txt
   assets/fetch-icon.png

4. How to use Fetch
   Paste a permitted video or playlist URL into the Video URL field.
   Pick a quality from the dropdown.
   Leave Playback mode on Smart Smooth for the recommended default.
   Use Fast when you want the quickest fetch and can accept that some videos may still stutter.
   Use Always Smooth when you want Fetch to always create a safe H.264/AAC MP4 after the download.
   Pick an Encoding speed when Playback mode is Smart Smooth or Always Smooth.
   Enable Playlist mode if you want the whole playlist.
   Enable Keep original streams if you want yt-dlp to keep the source audio/video files after merging or extracting.
   Enable Keep original fetched file if you want to keep both the fetched source file and the converted .smooth.mp4 file after smoothing.
   Click Fetch and watch the Activity Log for progress, errors, and completion.

5. Buttons in the UI
   Fetch:
   Starts the download using the current options.

   Update Engine:
   Runs:
   python3 -m pip install -U "yt-dlp[default]"

   Open Folder:
   Opens:
   ~/YouTubeDownloads

   Clear Log:
   Clears the live activity log.

   Inspect File:
   Opens a downloaded media file in ffprobe and prints codec details into the log.

6. Where files are saved
   Downloads are saved in:

   ~/YouTubeDownloads

   Single videos save directly in that folder.
   Playlist mode saves into:

   ~/YouTubeDownloads/<playlist title>/

7. Required packages
   setup.sh installs or updates:

   ffmpeg
   python3-tk
   python3-pip
   yt-dlp[default]

   It also ensures these lines exist in ~/.bashrc:

   export DENO_INSTALL="$HOME/.deno"
   export PATH="$DENO_INSTALL/bin:$PATH"

8. Common fixes
   Check the Activity Log first. yt-dlp and ffmpeg usually print the failing step.
   Run Update Engine if the extractor is outdated.
   Re-run setup.sh if ffmpeg, python3-tk, or pip are missing.
   If a playlist link only downloads one item, enable Playlist mode.
   If pip is blocked by your system Python policy, use the Python/pip setup where yt-dlp already works on your machine, then reopen Fetch.
