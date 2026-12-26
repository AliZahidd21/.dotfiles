#!/bin/bash
# Minimal Dark Glass Wlogout launcher (centered 3x2 grid)

if pgrep -x "wlogout" >/dev/null; then
    pkill -x "wlogout"
    exit 0
fi

wlogout \
  --protocol layer-shell \
  -b 3 \
  -c 0 \
  -r 0 \
  -T 260 \
  -B 260 \
  -L 420 \
  -R 420 &
