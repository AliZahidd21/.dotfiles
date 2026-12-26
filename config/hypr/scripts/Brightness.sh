#!/bin/bash
# Minimal Dark Glass Brightness control with native Wayland OSD

sDIR="$HOME/.config/hypr/scripts"
OSD="$sDIR/osd.py"
step=10

get_brightness() {
    brightnessctl -m | cut -d, -f4 | tr -d '%'
}

get_glyph() {
    local b=$1
    if (( b <= 25 )); then
        echo "󰃞"
    elif (( b <= 65 )); then
        echo "󰃟"
    else
        echo "󰃠"
    fi
}

change_brightness() {
    local delta=$1
    local current new glyph
    current=$(get_brightness)
    new=$((current + delta))
    (( new < 5 )) && new=5
    (( new > 100 )) && new=100
    brightnessctl set "${new}%" >/dev/null
    glyph=$(get_glyph "$new")
    python3 "$OSD" --icon "$glyph" --value "$new" --label "${new}%" &
}

case "$1" in
    --get) get_brightness ;;
    --inc) change_brightness "$step" ;;
    --dec) change_brightness "-$step" ;;
    *) get_brightness ;;
esac
