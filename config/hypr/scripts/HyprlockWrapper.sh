#!/bin/bash
# Live-blurred lock screen wrapper for Hyprlock + Hyprland (session_lock_xray)

# Atomic guard so concurrent lock triggers never stack overlays
exec 9>/tmp/hyprlock-wrapper.lock
flock -n 9 || exit 0

if pidof hyprlock >/dev/null 2>&1; then
    exit 0
fi

OVERLAY_SCRIPT="$HOME/.config/hypr/scripts/LockBlurOverlay.py"
OVERLAY_PID=""

# Save current desktop blur values so unlock restores them exactly
ORIG_BLUR_SIZE=$(hyprctl -j getoption decoration:blur:size 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin).get('int', 8))" 2>/dev/null || echo 8)
ORIG_BLUR_PASSES=$(hyprctl -j getoption decoration:blur:passes 2>/dev/null | python3 -c "import sys,json; print(json.load(sys.stdin).get('int', 2))" 2>/dev/null || echo 2)

cleanup() {
    hyprctl eval 'hl.unbind("space")' >/dev/null 2>&1 || true
    if [ -n "$OVERLAY_PID" ] && kill -0 "$OVERLAY_PID" 2>/dev/null; then
        kill "$OVERLAY_PID" 2>/dev/null
        sleep 0.05
        kill -9 "$OVERLAY_PID" 2>/dev/null || true
        wait "$OVERLAY_PID" 2>/dev/null || true
    fi
    pkill -f '[L]ockBlurOverlay.py' 2>/dev/null || true
    hyprctl eval "hl.config({ decoration = { blur = { size = $ORIG_BLUR_SIZE, passes = $ORIG_BLUR_PASSES } } })" >/dev/null 2>&1
}
trap cleanup EXIT INT TERM

# Slightly stronger frosted-glass blur while locked (restored on unlock)
hyprctl eval 'hl.config({ decoration = { blur = { size = 10, passes = 3 } } })' >/dev/null 2>&1

# Swallow the first Spacebar press on the lock screen so pressing Space before
# typing your password doesn't insert a leading space, then unbind itself
hyprctl eval 'hl.bind("space", function() hl.unbind("space") end, { locked = true })' >/dev/null 2>&1

# Launch fullscreen blur overlay beneath hyprlock
python3 "$OVERLAY_SCRIPT" --alpha 0.38 >/dev/null 2>&1 &
OVERLAY_PID=$!

# Wait briefly for the overlay layer to map before hyprlock renders
for _ in $(seq 1 20); do
    if hyprctl layers 2>/dev/null | grep -q "hyprlock-blur"; then
        break
    fi
    sleep 0.025
done

# Run hyprlock in the foreground so cleanup runs immediately on unlock
hyprlock "$@"
