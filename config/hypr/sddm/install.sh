#!/usr/bin/env bash
set -euo pipefail

THEME_DIR="/usr/share/sddm/themes/silent"
SRC_DIR="$HOME/.config/hypr/sddm"
VIDEO_SRC="$HOME/Pictures/wallpapers/divine-general-mahoraga.1920x1080.mp4"
FRAME_SRC="$HOME/Pictures/wallpapers/video-frame.jpg"

if [ ! -d "$THEME_DIR" ]; then
    echo "Error: $THEME_DIR not found." >&2
    exit 1
fi

echo "Installing Mahoraga SilentSDDM config (requires sudo)..."

# Backup metadata.desktop once
if [ ! -f "$THEME_DIR/metadata.desktop.bak" ]; then
    sudo cp "$THEME_DIR/metadata.desktop" "$THEME_DIR/metadata.desktop.bak"
fi

# Copy animated video, placeholder frame, and theme config with world-readable permissions
sudo install -m 644 "$VIDEO_SRC" "$THEME_DIR/backgrounds/mahoraga.mp4"
sudo install -m 644 "$FRAME_SRC" "$THEME_DIR/backgrounds/mahoraga.jpg"
sudo install -m 644 "$SRC_DIR/mahoraga.conf" "$THEME_DIR/configs/mahoraga.conf"

# Point metadata.desktop to configs/mahoraga.conf
sudo sed -i 's|^ConfigFile=.*|ConfigFile=configs/mahoraga.conf|' "$THEME_DIR/metadata.desktop"

echo "Done! SilentSDDM now uses configs/mahoraga.conf."
echo "Preview anytime with: $SRC_DIR/preview.sh"
