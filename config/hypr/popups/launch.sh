#!/usr/bin/env bash
set -euo pipefail

POPUP="${1:-}"
DIR="$HOME/.config/hypr/popups"
RUNDIR="${XDG_RUNTIME_DIR:-/tmp}/hypr-popups"
mkdir -p "$RUNDIR"

case "$POPUP" in
  wifi|bluetooth|audio) ;;
  *)
    echo "Usage: $0 {wifi|bluetooth|audio}" >&2
    exit 1
    ;;
esac

# Close SwayNC if open so popups never stack over it
swaync-client -cp >/dev/null 2>&1 || true

# Check if the requested popup is already open (toggle off)
TARGET_PID_FILE="$RUNDIR/$POPUP.pid"
WAS_RUNNING=false
if [[ -f "$TARGET_PID_FILE" ]]; then
  OLD_PID="$(cat "$TARGET_PID_FILE" 2>/dev/null || true)"
  if [[ -n "$OLD_PID" ]] && kill -0 "$OLD_PID" 2>/dev/null; then
    kill "$OLD_PID" 2>/dev/null || true
    WAS_RUNNING=true
  fi
  rm -f "$TARGET_PID_FILE"
fi

# Close any other open popup
for other in wifi bluetooth audio; do
  PF="$RUNDIR/$other.pid"
  if [[ -f "$PF" ]]; then
    OPID="$(cat "$PF" 2>/dev/null || true)"
    if [[ -n "$OPID" ]] && kill -0 "$OPID" 2>/dev/null; then
      kill "$OPID" 2>/dev/null || true
    fi
    rm -f "$PF"
  fi
done

if [[ "$WAS_RUNNING" == "true" ]]; then
  exit 0
fi

# Launch the requested popup detached and record its PID
python3 "$DIR/$POPUP.py" >/dev/null 2>&1 &
echo $! > "$TARGET_PID_FILE"
