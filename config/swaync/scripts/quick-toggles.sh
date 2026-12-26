#!/usr/bin/env bash
set -euo pipefail

case "${1:-}" in
  wifi-status)
    [[ "$(nmcli radio wifi 2>/dev/null || true)" == "enabled" ]] && echo true || echo false
    ;;
  wifi-toggle)
    if [[ "${SWAYNC_TOGGLE_STATE:-false}" == "true" ]]; then
      nmcli radio wifi on
    else
      nmcli radio wifi off
    fi
    ;;
  bt-status)
    bluetoothctl show 2>/dev/null | grep -q "Powered: yes" && echo true || echo false
    ;;
  bt-toggle)
    if [[ "${SWAYNC_TOGGLE_STATE:-false}" == "true" ]]; then
      bluetoothctl power on
    else
      bluetoothctl power off
    fi
    ;;
  mute-status)
    wpctl get-volume @DEFAULT_AUDIO_SINK@ 2>/dev/null | grep -q "MUTED" && echo true || echo false
    ;;
  mute-toggle)
    if [[ "${SWAYNC_TOGGLE_STATE:-false}" == "true" ]]; then
      wpctl set-mute @DEFAULT_AUDIO_SINK@ 1
    else
      wpctl set-mute @DEFAULT_AUDIO_SINK@ 0
    fi
    ;;
  night-status)
    [[ "$(cat "$HOME/.cache/.hyprsunset_state" 2>/dev/null || echo off)" == "on" ]] && echo true || echo false
    ;;
  night-toggle)
    "$HOME/.config/hypr/scripts/Hyprsunset.sh" toggle
    ;;
  lock)
    swaync-client -cp
    "$HOME/.config/hypr/scripts/LockScreen.sh"
    ;;
  power)
    swaync-client -cp
    "$HOME/.config/hypr/scripts/Wlogout.sh"
    ;;
  *)
    echo "Usage: $0 {wifi-status|wifi-toggle|bt-status|bt-toggle|mute-status|mute-toggle|night-status|night-toggle|lock|power}" >&2
    exit 1
    ;;
esac
