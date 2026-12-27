#!/usr/bin/env bash
set -euo pipefail

DIR="/home/alii/ember-wallpaper"
BIN="$DIR/ember-wallpaper"
PRESET="$DIR/preset.json"
LOG="/tmp/ember-wallpaper.log"
STATE_FILE="$HOME/.cache/ember-prev-wallpaper"
WAYBAR_COLORS="$HOME/.config/waybar/wallust/colors-waybar.css"
WAYBAR_BACKUP="$HOME/.cache/ember-prev-waybar-colors.css"
STARTUP_CONF="$HOME/.config/hypr/UserConfigs/Startup_Apps.conf"
FALLBACK_VIDEO="/home/alii/Pictures/wallpapers/divine-general-mahoraga.1920x1080.mp4"

reload_waybar() {
    if pgrep -x waybar >/dev/null; then
        pkill -SIGUSR2 -x waybar 2>/dev/null || true
    fi
}

apply_ember_waybar_colors() {
    mkdir -p "$HOME/.cache" "$(dirname "$WAYBAR_COLORS")"
    if [[ -f "$WAYBAR_COLORS" ]] && ! grep -q "ember-wallpaper-theme" "$WAYBAR_COLORS" 2>/dev/null; then
        cp -f "$WAYBAR_COLORS" "$WAYBAR_BACKUP"
    fi
    cat > "$WAYBAR_COLORS" <<'EOF'
/* ember-wallpaper-theme */
@define-color foreground #E6E3DE;
@define-color background #07080A;
@define-color background-alt rgba(7,8,10,0.45);
@define-color cursor #FF9A1F;

@define-color color0 #0E1014;
@define-color color1 #0A0B0E;
@define-color color2 #121419;
@define-color color3 #181A20;
@define-color color4 #1A1C22;
@define-color color5 #262932;
@define-color color6 #303440;
@define-color color7 #DCD8D2;
@define-color color8 #5A5E6B;
@define-color color9 #16181E;
@define-color color10 #16181E;
@define-color color11 #1E2028;
@define-color color12 #07080A;
@define-color color13 #262932;
@define-color color14 #383C48;
@define-color color15 #F2EFE9;
EOF
    reload_waybar
}

restore_waybar_colors() {
    if [[ -f "$WAYBAR_BACKUP" ]]; then
        cp -f "$WAYBAR_BACKUP" "$WAYBAR_COLORS"
        reload_waybar
    fi
}

save_previous_wallpaper() {
    mkdir -p "$HOME/.cache"
    if pgrep -x mpvpaper >/dev/null; then
        local pid vid
        pid=$(pgrep -x mpvpaper | head -n1)
        vid=$(tr '\0' '\n' < "/proc/$pid/cmdline" 2>/dev/null | tail -n1 || true)
        if [[ -n "$vid" && -f "$vid" ]]; then
            printf 'mpvpaper:%s\n' "$vid" > "$STATE_FILE"
            return
        fi
    fi
    if pgrep -x swww-daemon >/dev/null && command -v swww >/dev/null 2>&1; then
        local img=""
        for _ in $(seq 1 10); do
            img=$(swww query 2>/dev/null | sed -n 's/.*currently displaying: image: //p' | head -n1 || true)
            if [[ -n "$img" && -f "$img" ]]; then
                printf 'swww:%s\n' "$img" > "$STATE_FILE"
                return
            fi
            sleep 0.1
        done
    fi
    if [[ ! -f "$STATE_FILE" ]]; then
        local rofi_wp
        rofi_wp=$(readlink -f "$HOME/.config/rofi/.current_wallpaper" 2>/dev/null || true)
        if [[ -n "$rofi_wp" && -f "$rofi_wp" ]]; then
            printf 'swww:%s\n' "$rofi_wp" > "$STATE_FILE"
            return
        fi
    fi
}

get_fallback_video() {
    if [[ -f "$STARTUP_CONF" ]]; then
        local line path
        line=$(grep -E '^\$livewallpaper=' "$STARTUP_CONF" | head -n1 || true)
        if [[ -n "$line" ]]; then
            path=${line#\$livewallpaper=}
            path=${path//\"/}
            path=${path//\$HOME/$HOME}
            if [[ -f "$path" ]]; then
                printf '%s\n' "$path"
                return
            fi
        fi
    fi
    printf '%s\n' "$FALLBACK_VIDEO"
}

start_ember() {
    save_previous_wallpaper
    pkill -x mpvpaper 2>/dev/null || true
    swww kill 2>/dev/null || true
    pkill -x ember-wallpaper 2>/dev/null || true
    sleep 0.15
    nohup setsid "$BIN" --config "$PRESET" "$@" >"$LOG" 2>&1 </dev/null &
    sleep 0.35
    if pgrep -x ember-wallpaper >/dev/null; then
        apply_ember_waybar_colors
        echo "Ember live wallpaper started (PID $(pgrep -x ember-wallpaper | head -n1)). Log: $LOG"
    else
        echo "Failed to start ember-wallpaper. Check $LOG:" >&2
        cat "$LOG" >&2
        exit 1
    fi
}

stop_ember() {
    pkill -x ember-wallpaper 2>/dev/null || true
    sleep 0.15

    local mode="mpvpaper"
    local target=""
    if [[ -f "$STATE_FILE" ]]; then
        local saved
        saved=$(cat "$STATE_FILE" 2>/dev/null || true)
        mode=${saved%%:*}
        target=${saved#*:}
    fi

    if [[ "$mode" == "swww" && -f "$target" ]]; then
        if ! pgrep -x swww-daemon >/dev/null; then
            nohup setsid swww-daemon --format xrgb >/dev/null 2>&1 </dev/null &
            for _ in $(seq 1 20); do
                swww query >/dev/null 2>&1 && break
                sleep 0.1
            done
        fi
        swww img "$target" --transition-type fade --transition-duration 0.4 >/dev/null 2>&1 || true
        echo "Stopped ember-wallpaper and restored swww wallpaper: $target"
    else
        if [[ -z "$target" || ! -f "$target" ]]; then
            target=$(get_fallback_video)
        fi
        if [[ -f "$target" ]] && ! pgrep -x mpvpaper >/dev/null; then
            nohup setsid mpvpaper '*' -o "load-scripts=no no-audio --loop" "$target" >/dev/null 2>&1 </dev/null &
            echo "Stopped ember-wallpaper and restored mpvpaper: $target"
        else
            echo "Stopped ember-wallpaper."
        fi
    fi

    restore_waybar_colors
}

case "${1:-toggle}" in
    start)
        shift || true
        start_ember "$@"
        ;;
    demo)
        shift || true
        start_ember --demo "$@"
        ;;
    stop|restore)
        stop_ember
        ;;
    toggle)
        if pgrep -x ember-wallpaper >/dev/null; then
            stop_ember
        else
            start_ember
        fi
        ;;
    status)
        if pgrep -x ember-wallpaper >/dev/null; then
            ps -o pid,pcpu,pmem,cmd -p "$(pgrep -x ember-wallpaper | head -n1)"
            tail -n 5 "$LOG" 2>/dev/null || true
        else
            echo "ember-wallpaper is not running."
        fi
        ;;
    *)
        echo "Usage: $0 {start|demo|stop|toggle|status} [extra ember-wallpaper flags]"
        exit 1
        ;;
esac
