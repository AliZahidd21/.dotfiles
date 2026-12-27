#!/usr/bin/env bash
# sync.sh — Sync live dotfiles, rice configs, themes, scripts, and manifests into this repo.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOME_DIR="${HOME}"

log()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[warn]\033[0m %s\n' "$*"; }

copy_clean_dir() {
    local src="$1"
    local dst="$2"
    if [[ ! -d "$src" ]]; then
        warn "Missing source directory: $src"
        return 0
    fi
    rm -rf "$dst"
    mkdir -p "$(dirname "$dst")"
    cp -a "$src" "$dst"
    # Strip nested git metadata and Python caches
    find "$dst" \( -name '.git' -o -name '.gitignore.bak' -o -name '__pycache__' \) -exec rm -rf {} + 2>/dev/null || true
    find "$dst" -type f \( -name '*.bak' -o -name '*.pyc' -o -name '*.pyo' \) -delete 2>/dev/null || true
}

copy_file_if_exists() {
    local src="$1"
    local dst="$2"
    if [[ ! -f "$src" ]]; then
        warn "Missing source file: $src"
        return 0
    fi
    mkdir -p "$(dirname "$dst")"
    cp -a "$src" "$dst"
}

log "Syncing home dotfiles..."
rm -rf "$REPO_DIR/home"
mkdir -p "$REPO_DIR/home"
for f in .zshrc .zprofile .bashrc .profile .gtkrc-2.0; do
    copy_file_if_exists "$HOME_DIR/$f" "$REPO_DIR/home/$f"
done

log "Syncing ~/.config rice directories..."
rm -rf "$REPO_DIR/config"
mkdir -p "$REPO_DIR/config"

CONFIG_DIRS=(
    ags
    btop
    cava
    chrome-rice
    fastfetch
    fish
    gtk-3.0
    gtk-4.0
    hypr
    kitty
    Kvantum
    MangoHud
    nwg-displays
    nwg-look
    qt5ct
    qt6ct
    quickshell
    rofi
    spicetify
    swappy
    swaync
    Thunar
    wallust
    waybar
    wlogout
    xfce4
    xsettingsd
)

for d in "${CONFIG_DIRS[@]}"; do
    copy_clean_dir "$HOME_DIR/.config/$d" "$REPO_DIR/config/$d"
done

CONFIG_FILES=(
    chrome-flags.conf
    starship.toml
    dolphinrc
    kdeglobals
    mimeapps.list
    yad.conf
    QtProject.conf
)

for f in "${CONFIG_FILES[@]}"; do
    copy_file_if_exists "$HOME_DIR/.config/$f" "$REPO_DIR/config/$f"
done

# Selected autostart overrides & systemd user service masks
copy_file_if_exists "$HOME_DIR/.config/autostart/localsearch-3.desktop" "$REPO_DIR/config/autostart/localsearch-3.desktop"
if [[ -L "$HOME_DIR/.config/systemd/user/swaync.service" || -f "$HOME_DIR/.config/systemd/user/swaync.service" ]]; then
    mkdir -p "$REPO_DIR/config/systemd/user"
    cp -a "$HOME_DIR/.config/systemd/user/swaync.service" "$REPO_DIR/config/systemd/user/swaync.service"
fi

# Prune caches, runtime files, and machine-specific noise from copied ~/.config
rm -f  "$REPO_DIR/config/btop/btop.log"
rm -f  "$REPO_DIR/config/chrome-rice/theme/Cached Theme.pak"
rm -f  "$REPO_DIR/config/gtk-3.0/bookmarks"
rm -f  "$REPO_DIR/config/rofi/.current_wallpaper"
rm -f  "$REPO_DIR/config/hypr/.initial_startup_done"
rm -f  "$REPO_DIR/config/hypr/wallpaper_effects/.wallpaper_current"
rm -f  "$REPO_DIR/config/hypr/wallpaper_effects/.wallpaper_modified"
rm -rf "$REPO_DIR/config/spicetify/CustomApps/marketplace-tmp"
rm -f  "$REPO_DIR/config/spicetify/CustomApps/marketplace-dist.zip"

# Normalize Waybar active config/style symlinks to portable relative paths
if [[ -L "$HOME_DIR/.config/waybar/config" ]]; then
    target="$(readlink "$HOME_DIR/.config/waybar/config")"
    rel_target="${target#"$HOME_DIR/.config/waybar/"}"
    ln -sfn "$rel_target" "$REPO_DIR/config/waybar/config"
fi
if [[ -L "$HOME_DIR/.config/waybar/style.css" ]]; then
    target="$(readlink "$HOME_DIR/.config/waybar/style.css")"
    rel_target="${target#"$HOME_DIR/.config/waybar/"}"
    ln -sfn "$rel_target" "$REPO_DIR/config/waybar/style.css"
fi

log "Syncing ~/.local/share rice assets..."
rm -rf "$REPO_DIR/local"
copy_file_if_exists "$HOME_DIR/.local/share/applications/ember-studio.desktop" "$REPO_DIR/local/share/applications/ember-studio.desktop"
copy_file_if_exists "$HOME_DIR/.local/share/color-schemes/MinimalDark.colors" "$REPO_DIR/local/share/color-schemes/MinimalDark.colors"
copy_file_if_exists "$HOME_DIR/.local/share/nwg-look/gsettings" "$REPO_DIR/local/share/nwg-look/gsettings"

log "Syncing ~/ember-wallpaper (source & scripts only)..."
rm -rf "$REPO_DIR/ember-wallpaper"
if [[ -d "$HOME_DIR/ember-wallpaper" ]]; then
    mkdir -p "$REPO_DIR/ember-wallpaper"
    copy_clean_dir "$HOME_DIR/ember-wallpaper/src" "$REPO_DIR/ember-wallpaper/src"
    copy_clean_dir "$HOME_DIR/ember-wallpaper/protocols" "$REPO_DIR/ember-wallpaper/protocols"
    for f in Makefile ember-studio.py ember-toggle.sh preset.json; do
        copy_file_if_exists "$HOME_DIR/ember-wallpaper/$f" "$REPO_DIR/ember-wallpaper/$f"
    done
fi

log "Syncing lightweight GTK themes from ~/.themes..."
rm -rf "$REPO_DIR/themes"
mkdir -p "$REPO_DIR/themes"
for t in Flat-Remix-GTK-Blue-Dark Flat-Remix-GTK-Blue-Light; do
    copy_clean_dir "$HOME_DIR/.themes/$t" "$REPO_DIR/themes/$t"
done

log "Syncing wallpapers (excluding >30 MB videos)..."
rm -rf "$REPO_DIR/wallpapers"
if [[ -d "$HOME_DIR/Pictures/wallpapers" ]]; then
    copy_clean_dir "$HOME_DIR/Pictures/wallpapers" "$REPO_DIR/wallpapers"
    rm -f "$REPO_DIR/wallpapers/Cooltropolis_4k.mp4" "$REPO_DIR/wallpapers/itadori-yuji.mp4"
fi

log "Syncing system configs (SDDM, GRUB, keyd, TLP, cursors)..."
rm -rf "$REPO_DIR/system"
mkdir -p "$REPO_DIR/system/etc/default" "$REPO_DIR/system/etc/keyd" \
         "$REPO_DIR/system/etc/tlp.d" \
         "$REPO_DIR/system/sddm/themes" "$REPO_DIR/system/grub/themes" \
         "$REPO_DIR/system/icons"

copy_file_if_exists "/etc/sddm.conf" "$REPO_DIR/system/etc/sddm.conf"
copy_file_if_exists "/etc/default/grub" "$REPO_DIR/system/etc/default/grub"
copy_file_if_exists "/etc/keyd/default.conf" "$REPO_DIR/system/etc/keyd/default.conf"
copy_file_if_exists "/etc/tlp.d/01-custom.conf" "$REPO_DIR/system/etc/tlp.d/01-custom.conf"
[[ -f "/etc/systemd/zram-generator.conf" ]] && copy_file_if_exists "/etc/systemd/zram-generator.conf" "$REPO_DIR/system/etc/systemd/zram-generator.conf"

copy_clean_dir "/usr/share/icons/LyraB-cursors" "$REPO_DIR/system/icons/LyraB-cursors"
copy_clean_dir "/usr/share/sddm/themes/silent" "$REPO_DIR/system/sddm/themes/silent"
copy_clean_dir "/usr/share/sddm/themes/simple_sddm_2" "$REPO_DIR/system/sddm/themes/simple_sddm_2"
copy_clean_dir "/boot/grub/themes/Elegant-mojave-blur-grub-themes" "$REPO_DIR/system/grub/themes/Elegant-mojave-blur-grub-themes"

log "Generating package and font manifests..."
mkdir -p "$REPO_DIR/packages"

if command -v apt-mark >/dev/null 2>&1; then
    apt-mark showmanual | sort -u > "$REPO_DIR/packages/apt-manual.txt"
fi
if command -v flatpak >/dev/null 2>&1; then
    flatpak list --app --columns=application,name | sort -u > "$REPO_DIR/packages/flatpak.txt"
fi
if command -v snap >/dev/null 2>&1; then
    snap list > "$REPO_DIR/packages/snap.txt"
fi
if [[ -d /usr/local/bin ]]; then
    ls -1 /usr/local/bin | sort > "$REPO_DIR/packages/local-bin-custom.txt"
fi
if command -v fc-list >/dev/null 2>&1; then
    {
        echo "# Custom fonts in /usr/local/share/fonts"
        ls -1 /usr/local/share/fonts 2>/dev/null || true
        echo ""
        echo "# All installed font families (fc-list)"
        fc-list : family | sort -u
    } > "$REPO_DIR/packages/fonts.txt"
fi
if [[ -d "$HOME_DIR/.oh-my-zsh/custom/plugins" ]]; then
    ls -1 "$HOME_DIR/.oh-my-zsh/custom/plugins" | grep -v '^example$' | sort > "$REPO_DIR/packages/oh-my-zsh-plugins.txt" || true
fi

log "Sync complete! Repo size:"
du -sh "$REPO_DIR" --exclude='.git'
