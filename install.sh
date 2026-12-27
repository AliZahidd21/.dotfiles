#!/usr/bin/env bash
# install.sh — Restore dotfiles, Minimal Glass Hyprland rice, ember-wallpaper, and optional system themes.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKUP_DIR="$HOME/.dotfiles-backup-$(date +%Y%m%d-%H%M%S)"

DO_USER=0
DO_EMBER=0
DO_WALLPAPERS=0
DO_SYSTEM=0
DRY_RUN=0

usage() {
    cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Options:
  --user          Install home/, config/, local/, and themes/ (default if no flags given)
  --ember         Copy ~/ember-wallpaper source and compile it with make
  --wallpapers    Copy wallpapers/ to ~/Pictures/wallpapers/
  --system        Install SDDM, GRUB, keyd, and LyraB-cursors (requires sudo)
  --all           Run --user, --ember, --wallpapers, and --system
  --dry-run       Show what would be done without modifying anything
  -h, --help      Show this help message

Existing files/directories are backed up to ~/.dotfiles-backup-<timestamp>/ before overwrite.
EOF
}

if [[ $# -eq 0 ]]; then
    DO_USER=1
else
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --user)       DO_USER=1 ;;
            --ember)      DO_EMBER=1 ;;
            --wallpapers) DO_WALLPAPERS=1 ;;
            --system)     DO_SYSTEM=1 ;;
            --all)        DO_USER=1; DO_EMBER=1; DO_WALLPAPERS=1; DO_SYSTEM=1 ;;
            --dry-run)    DRY_RUN=1 ;;
            -h|--help)    usage; exit 0 ;;
            *)            printf 'Unknown option: %s\n' "$1" >&2; usage; exit 1 ;;
        esac
        shift
    done
fi

log()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[warn]\033[0m %s\n' "$*"; }

run() {
    if [[ "$DRY_RUN" -eq 1 ]]; then
        printf '[dry-run] %s\n' "$*"
    else
        "$@"
    fi
}

backup_path() {
    local target="$1"
    if [[ -e "$target" || -L "$target" ]]; then
        local rel="${target#"$HOME/"}"
        local dest="$BACKUP_DIR/$rel"
        run mkdir -p "$(dirname "$dest")"
        run mv "$target" "$dest"
    fi
}

install_item() {
    local src="$1"
    local dst="$2"
    backup_path "$dst"
    run mkdir -p "$(dirname "$dst")"
    run cp -a "$src" "$dst"
}

if [[ "$DO_USER" -eq 1 ]]; then
    log "Installing home dotfiles..."
    for f in "$REPO_DIR"/home/.[!.]*; do
        [[ -e "$f" ]] || continue
        install_item "$f" "$HOME/$(basename "$f")"
    done

    log "Installing ~/.config rice directories & files..."
    run mkdir -p "$HOME/.config"
    for item in "$REPO_DIR"/config/*; do
        [[ -e "$item" ]] || continue
        base="$(basename "$item")"
        # Merge selective subdirectories instead of replacing the entire target dir
        if [[ "$base" == "autostart" || "$base" == "systemd" ]]; then
            while IFS= read -r -d '' f; do
                rel="${f#"$REPO_DIR/config/"}"
                install_item "$f" "$HOME/.config/$rel"
            done < <(find "$item" \( -type f -o -type l \) -print0)
        else
            install_item "$item" "$HOME/.config/$base"
        fi
    done

    log "Installing ~/.local/share assets..."
    if [[ -d "$REPO_DIR/local/share" ]]; then
        while IFS= read -r -d '' f; do
            rel="${f#"$REPO_DIR/local/share/"}"
            install_item "$f" "$HOME/.local/share/$rel"
        done < <(find "$REPO_DIR/local/share" -type f -print0)
    fi

    log "Installing GTK themes to ~/.themes..."
    if [[ -d "$REPO_DIR/themes" ]]; then
        run mkdir -p "$HOME/.themes"
        for t in "$REPO_DIR"/themes/*; do
            [[ -d "$t" ]] || continue
            install_item "$t" "$HOME/.themes/$(basename "$t")"
        done
    fi

    log "Ensuring script executable permissions..."
    if [[ "$DRY_RUN" -eq 0 ]]; then
        find "$HOME/.config/hypr/scripts" "$HOME/.config/hypr/UserScripts" \
             "$HOME/.config/hypr/popups" "$HOME/.config/hypr/sddm" \
             "$HOME/.config/swaync/scripts" \
             -type f \( -name '*.sh' -o -name '*.py' \) -exec chmod +x {} + 2>/dev/null || true
    fi
fi

if [[ "$DO_EMBER" -eq 1 ]]; then
    log "Installing ~/ember-wallpaper..."
    install_item "$REPO_DIR/ember-wallpaper" "$HOME/ember-wallpaper"
    if [[ "$DRY_RUN" -eq 0 ]]; then
        chmod +x "$HOME/ember-wallpaper/ember-studio.py" "$HOME/ember-wallpaper/ember-toggle.sh" 2>/dev/null || true
        if command -v make >/dev/null 2>&1; then
            log "Building ember-wallpaper..."
            make -C "$HOME/ember-wallpaper" || warn "make failed — install Wayland/OpenGL/PipeWire dev headers and run 'make -C ~/ember-wallpaper'"
        else
            warn "'make' not found — build ~/ember-wallpaper manually after installing build dependencies."
        fi
    fi
fi

if [[ "$DO_WALLPAPERS" -eq 1 ]]; then
    log "Installing wallpapers to ~/Pictures/wallpapers..."
    run mkdir -p "$HOME/Pictures/wallpapers"
    for item in "$REPO_DIR"/wallpapers/*; do
        [[ -e "$item" ]] || continue
        run cp -a "$item" "$HOME/Pictures/wallpapers/"
    done
fi

if [[ "$DO_SYSTEM" -eq 1 ]]; then
    log "Installing system-level configs (SDDM, GRUB, keyd, TLP, cursors) with sudo..."
    run sudo mkdir -p /etc/keyd /etc/tlp.d /etc/systemd /usr/share/sddm/themes /boot/grub/themes /usr/share/icons

    [[ -f "$REPO_DIR/system/etc/sddm.conf" ]] && run sudo cp -a "$REPO_DIR/system/etc/sddm.conf" /etc/sddm.conf
    [[ -f "$REPO_DIR/system/etc/keyd/default.conf" ]] && run sudo cp -a "$REPO_DIR/system/etc/keyd/default.conf" /etc/keyd/default.conf
    [[ -f "$REPO_DIR/system/etc/default/grub" ]] && run sudo cp -a "$REPO_DIR/system/etc/default/grub" /etc/default/grub
    [[ -f "$REPO_DIR/system/etc/tlp.d/01-custom.conf" ]] && run sudo cp -a "$REPO_DIR/system/etc/tlp.d/01-custom.conf" /etc/tlp.d/01-custom.conf
    [[ -f "$REPO_DIR/system/etc/systemd/zram-generator.conf" ]] && run sudo cp -a "$REPO_DIR/system/etc/systemd/zram-generator.conf" /etc/systemd/zram-generator.conf

    [[ -d "$REPO_DIR/system/icons/LyraB-cursors" ]] && run sudo cp -a "$REPO_DIR/system/icons/LyraB-cursors" /usr/share/icons/
    [[ -d "$REPO_DIR/system/sddm/themes/silent" ]] && run sudo cp -a "$REPO_DIR/system/sddm/themes/silent" /usr/share/sddm/themes/
    [[ -d "$REPO_DIR/system/sddm/themes/simple_sddm_2" ]] && run sudo cp -a "$REPO_DIR/system/sddm/themes/simple_sddm_2" /usr/share/sddm/themes/
    [[ -d "$REPO_DIR/system/grub/themes/Elegant-mojave-blur-grub-themes" ]] && run sudo cp -a "$REPO_DIR/system/grub/themes/Elegant-mojave-blur-grub-themes" /boot/grub/themes/

    warn "System files copied. Remember to apply them:"
    printf '  sudo update-grub\n'
    printf '  sudo systemctl enable --now keyd && sudo keyd reload\n'
fi

log "Done!"
if [[ -d "$BACKUP_DIR" ]]; then
    printf 'Previous configs were backed up to: %s\n' "$BACKUP_DIR"
fi

cat <<'EOF'

Post-install reminders:
  1. Chrome rice: open chrome://extensions -> enable Developer Mode -> Load unpacked:
       ~/.config/chrome-rice/theme
       ~/.config/chrome-rice/newtab
  2. Spotify rice: run `spicetify apply` (after installing Spicetify).
  3. Reload Hyprland (`hyprctl reload`), Waybar, and SwayNC (`swaync-client -rs`).
  4. See packages/ for installed APT, Flatpak, Snap, custom /usr/local/bin, and font lists.
EOF
