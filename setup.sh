#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$HOME/Fetch"
LEGACY_DIR="$HOME/NovisPlayer"
ASSETS_DIR="$APP_DIR/assets"
DOWNLOAD_DIR="$HOME/YouTubeDownloads"
APPLICATIONS_DIR="$HOME/.local/share/applications"
DESKTOP_SHORTCUT="$HOME/Desktop/Fetch.desktop"
MENU_LAUNCHER="$APPLICATIONS_DIR/fetch.desktop"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$APP_DIR"
mkdir -p "$ASSETS_DIR"
mkdir -p "$DOWNLOAD_DIR"
mkdir -p "$APPLICATIONS_DIR"
mkdir -p "$HOME/Desktop"

copy_into_app_dir() {
    local source_file="$1"
    local target_file="$2"

    if [ -f "$source_file" ]; then
        install -m 0644 "$source_file" "$target_file"
    fi
}

copy_into_app_dir "$SCRIPT_DIR/fetch.py" "$APP_DIR/fetch.py"
copy_into_app_dir "$SCRIPT_DIR/setup.sh" "$APP_DIR/setup.sh"
copy_into_app_dir "$SCRIPT_DIR/fetch.desktop" "$APP_DIR/fetch.desktop"
copy_into_app_dir "$SCRIPT_DIR/README.txt" "$APP_DIR/README.txt"
copy_into_app_dir "$SCRIPT_DIR/assets/fetch-icon.png" "$ASSETS_DIR/fetch-icon.png"

if [ -d "$LEGACY_DIR" ] && [ "$LEGACY_DIR" != "$APP_DIR" ]; then
    if [ -f "$LEGACY_DIR/README.txt" ] && [ ! -f "$APP_DIR/README.txt" ]; then
        install -m 0644 "$LEGACY_DIR/README.txt" "$APP_DIR/README.txt"
    fi
fi

sudo apt update
sudo apt install -y ffmpeg python3-tk python3-pip
python3 -m pip install -U "yt-dlp[default]"

BASHRC="$HOME/.bashrc"
DENO_LINE_1='export DENO_INSTALL="$HOME/.deno"'
DENO_LINE_2='export PATH="$DENO_INSTALL/bin:$PATH"'

touch "$BASHRC"
grep -Fqx "$DENO_LINE_1" "$BASHRC" || printf '\n%s\n' "$DENO_LINE_1" >> "$BASHRC"
grep -Fqx "$DENO_LINE_2" "$BASHRC" || printf '%s\n' "$DENO_LINE_2" >> "$BASHRC"

install -m 0644 "$APP_DIR/fetch.desktop" "$MENU_LAUNCHER"
install -m 0644 "$APP_DIR/fetch.desktop" "$DESKTOP_SHORTCUT"

chmod +x "$APP_DIR/fetch.py"
chmod +x "$APP_DIR/setup.sh"
chmod +x "$APP_DIR/fetch.desktop"
chmod +x "$MENU_LAUNCHER"
chmod +x "$DESKTOP_SHORTCUT"

rm -f "$APPLICATIONS_DIR/np-novis-player.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPLICATIONS_DIR"
fi

printf '\nFetch is installed.\n'
printf 'App folder: %s\n' "$APP_DIR"
printf 'Menu launcher: %s\n' "$MENU_LAUNCHER"
printf 'Desktop launcher: %s\n' "$DESKTOP_SHORTCUT"
printf 'Downloads folder: %s\n' "$DOWNLOAD_DIR"
printf 'Launch Fetch from the applications menu or by double-clicking the Desktop icon.\n'
printf 'If the desktop icon does not launch immediately, right-click Fetch.desktop on the Desktop and choose "Allow Launching".\n'
