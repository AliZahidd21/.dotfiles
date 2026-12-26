#!/bin/bash
# Minimal Dark Glass Volume & Mic control with native Wayland OSD

sDIR="$HOME/.config/hypr/scripts"
OSD="$sDIR/osd.py"

get_volume_num() {
    pamixer --get-volume
}

get_volume() {
    local volume
    volume=$(get_volume_num)
    if [[ "$(pamixer --get-mute)" == "true" ]] || [[ "$volume" -eq "0" ]]; then
        echo "Muted"
    else
        echo "$volume %"
    fi
}

get_vol_glyph() {
    local vol=$1
    local muted=$2
    if [[ "$muted" == "true" ]] || [[ "$vol" -eq 0 ]]; then
        echo "󰖁"
    elif [[ "$vol" -le 30 ]]; then
        echo "󰕿"
    elif [[ "$vol" -le 65 ]]; then
        echo "󰖀"
    else
        echo "󰕾"
    fi
}

show_vol_osd() {
    local vol muted icon
    vol=$(get_volume_num)
    muted=$(pamixer --get-mute)
    icon=$(get_vol_glyph "$vol" "$muted")
    if [[ "$muted" == "true" ]]; then
        python3 "$OSD" --icon "$icon" --value "$vol" --label "Muted" --muted &
    else
        python3 "$OSD" --icon "$icon" --value "$vol" --label "${vol}%" &
        "$sDIR/Sounds.sh" --volume &
    fi
}

show_mic_osd() {
    local vol muted icon
    vol=$(pamixer --default-source --get-volume)
    muted=$(pamixer --default-source --get-mute)
    if [[ "$muted" == "true" ]]; then
        python3 "$OSD" --icon "󰍭" --value "$vol" --label "Muted" --muted &
    else
        python3 "$OSD" --icon "󰍬" --value "$vol" --label "${vol}%" &
    fi
}

inc_volume() {
    if [ "$(pamixer --get-mute)" == "true" ]; then
        pamixer -u
    else
        pamixer -i 5 --allow-boost --set-limit 150
    fi
    show_vol_osd
}

dec_volume() {
    if [ "$(pamixer --get-mute)" == "true" ]; then
        pamixer -u
    else
        pamixer -d 5
    fi
    show_vol_osd
}

toggle_mute() {
    pamixer -t
    show_vol_osd
}

toggle_mic() {
    pamixer --default-source -t
    show_mic_osd
}

inc_mic_volume() {
    if [ "$(pamixer --default-source --get-mute)" == "true" ]; then
        pamixer --default-source -u
    else
        pamixer --default-source -i 5
    fi
    show_mic_osd
}

dec_mic_volume() {
    if [ "$(pamixer --default-source --get-mute)" == "true" ]; then
        pamixer --default-source -u
    else
        pamixer --default-source -d 5
    fi
    show_mic_osd
}

case "$1" in
    --get) get_volume ;;
    --inc) inc_volume ;;
    --dec) dec_volume ;;
    --toggle) toggle_mute ;;
    --toggle-mic) toggle_mic ;;
    --mic-inc) inc_mic_volume ;;
    --mic-dec) dec_mic_volume ;;
    *) get_volume ;;
esac
