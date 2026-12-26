#!/usr/bin/env bash
set -euo pipefail

# Preview the Mahoraga SilentSDDM theme in a live window (no sudo required!)
PREVIEW_DIR="/tmp/sddm-silent-mahoraga-preview"
THEME_DIR="/usr/share/sddm/themes/silent"
SRC_DIR="$HOME/.config/hypr/sddm"

rm -rf "$PREVIEW_DIR"
mkdir -p "$PREVIEW_DIR/configs" "$PREVIEW_DIR/backgrounds"

# Link theme assets from /usr/share/sddm/themes/silent
for item in Main.qml qmldir components fonts icons translations; do
    if [ -e "$THEME_DIR/$item" ]; then
        ln -s "$THEME_DIR/$item" "$PREVIEW_DIR/$item"
    fi
done

ln -s "$HOME/Pictures/wallpapers/divine-general-mahoraga.1920x1080.mp4" "$PREVIEW_DIR/backgrounds/mahoraga.mp4"
ln -s "$HOME/Pictures/wallpapers/video-frame.jpg" "$PREVIEW_DIR/backgrounds/mahoraga.jpg"
cp "$SRC_DIR/mahoraga.conf" "$PREVIEW_DIR/configs/mahoraga.conf"
sed 's|^ConfigFile=.*|ConfigFile=configs/mahoraga.conf|' "$THEME_DIR/metadata.desktop" > "$PREVIEW_DIR/metadata.desktop"

echo "Launching SDDM preview window (close window or press Esc/Ctrl+C to exit)..."
echo "Press Space/any key in the preview to see the blur transition into the login screen."
cd "$PREVIEW_DIR"
env -u QT_QPA_PLATFORMTHEME \
    QT_QUICK_CONTROLS_STYLE=Basic \
    QT_IM_MODULE=qtvirtualkeyboard \
    QML2_IMPORT_PATH="$PREVIEW_DIR/components/" \
    sddm-greeter-qt6 --test-mode --theme "$PREVIEW_DIR"
