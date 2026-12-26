#!/usr/bin/env python3
"""Minimal Dark Glass Wayland OSD daemon & client (Volume / Brightness / Mic / Caps).

Uses GTK3 + GtkLayerShell (namespace: hypr-osd) with dynamic Wallust colors
matching SwayNC, Waybar, and custom GTK4 popups.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

SOCK_PATH = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "hypr-osd.sock"
WALLUST_CSS = Path.home() / ".config/waybar/wallust/colors-waybar.css"


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    if len(value) != 6:
        return (45, 45, 44)
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def _mix(c1: tuple[int, int, int], c2: tuple[int, int, int], ratio: float) -> tuple[int, int, int]:
    inv = 1.0 - ratio
    return (
        int(round(c1[0] * inv + c2[0] * ratio)),
        int(round(c1[1] * inv + c2[1] * ratio)),
        int(round(c1[2] * inv + c2[2] * ratio)),
    )


def _rgba(rgb: tuple[int, int, int], alpha: float) -> str:
    return f"rgba({rgb[0]}, {rgb[1]}, {rgb[2]}, {alpha:.3f})"


def _rgb(rgb: tuple[int, int, int]) -> str:
    return f"rgb({rgb[0]}, {rgb[1]}, {rgb[2]})"


def load_wallust_colors() -> dict[str, str]:
    defaults = {
        "background": "#2D2D2C",
        "foreground": "#D0D2CF",
        "color14": "#797F76",
    }
    if not WALLUST_CSS.exists():
        return defaults
    try:
        text = WALLUST_CSS.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return defaults
    found = dict(defaults)
    for m in re.finditer(r"@define-color\s+([\w-]+)\s+(#[0-9a-fA-F]{3,6})\s*;", text):
        found[m.group(1)] = m.group(2)
    return found


def build_css() -> str:
    c = load_wallust_colors()
    bg = _hex_to_rgb(c["background"])
    fg = _hex_to_rgb(c["foreground"])
    c14 = _hex_to_rgb(c["color14"])

    pill_bg = _rgba(_mix(bg, (9, 9, 11), 0.74), 0.88)
    border_strong = _rgba(fg, 0.16)
    ink_primary = _rgb(_mix(fg, (255, 255, 255), 0.38))
    ink_muted = _rgba(fg, 0.48)
    accent = _rgb(_mix(c14, fg, 0.34))
    track_bg = _rgba(fg, 0.12)

    return f"""
window {{
  background-color: transparent;
}}

.osd-pill {{
  background-color: {pill_bg};
  border: 1px solid {border_strong};
  border-radius: 999px;
  padding: 10px 18px;
}}

.osd-icon {{
  font-family: "JetBrainsMono Nerd Font Propo", "JetBrainsMono Nerd Font", monospace;
  font-size: 17px;
  color: {ink_primary};
  min-width: 22px;
}}

.osd-icon.muted {{
  color: {ink_muted};
}}

.osd-label {{
  font-family: "Lato", "Red Hat Text", sans-serif;
  font-size: 12.5px;
  font-weight: 700;
  color: {ink_primary};
  min-width: 40px;
}}

.osd-label.muted {{
  color: {ink_muted};
}}

progressbar trough {{
  min-height: 6px;
  min-width: 148px;
  border-radius: 999px;
  background-color: {track_bg};
  border: none;
}}

progressbar progress {{
  min-height: 6px;
  border-radius: 999px;
  background-color: {accent};
  border: none;
}}

progressbar.muted progress {{
  background-color: {ink_muted};
}}

progressbar.boost progress {{
  background-color: #fbbf24;
}}
"""


def run_daemon() -> int:
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import Gdk, GLib, Gtk, GtkLayerShell

    Gtk.init([])

    provider = Gtk.CssProvider()
    last_mtime = 0.0

    def refresh_css() -> None:
        nonlocal last_mtime
        try:
            mtime = WALLUST_CSS.stat().st_mtime if WALLUST_CSS.exists() else 0.0
        except OSError:
            mtime = 0.0
        if mtime != last_mtime or last_mtime == 0.0:
            last_mtime = mtime
            provider.load_from_data(build_css().encode("utf-8"))

    refresh_css()
    screen = Gdk.Screen.get_default()
    if screen is not None:
        Gtk.StyleContext.add_provider_for_screen(
            screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )

    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_decorated(False)
    win.set_resizable(False)
    win.set_app_paintable(True)
    visual = win.get_screen().get_rgba_visual()
    if visual is not None and win.get_screen().is_composited():
        win.set_visual(visual)

    GtkLayerShell.init_for_window(win)
    GtkLayerShell.set_layer(win, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_namespace(win, "hypr-osd")
    GtkLayerShell.set_exclusive_zone(win, -1)
    GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.NONE)
    GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.BOTTOM, True)
    GtkLayerShell.set_margin(win, GtkLayerShell.Edge.BOTTOM, 68)

    box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    box.get_style_context().add_class("osd-pill")

    icon_lbl = Gtk.Label(label="󰕾")
    icon_lbl.get_style_context().add_class("osd-icon")

    bar = Gtk.ProgressBar()
    bar.set_valign(Gtk.Align.CENTER)
    bar.set_hexpand(True)

    text_lbl = Gtk.Label(label="50%")
    text_lbl.set_xalign(1.0)
    text_lbl.get_style_context().add_class("osd-label")

    box.pack_start(icon_lbl, False, False, 0)
    box.pack_start(bar, True, True, 0)
    box.pack_end(text_lbl, False, False, 0)
    win.add(box)

    hide_source_id: list[int | None] = [None]

    def do_hide() -> bool:
        hide_source_id[0] = None
        win.hide()
        return False

    def apply_payload(payload: dict) -> bool:
        refresh_css()
        icon = str(payload.get("icon", "󰕾"))
        value = int(payload.get("value", 0))
        label = str(payload.get("label", f"{value}%"))
        muted = bool(payload.get("muted", False))
        timeout_ms = int(payload.get("timeout", 1600))

        icon_lbl.set_text(icon)
        text_lbl.set_text(label)

        frac = max(0.0, min(1.0, value / 100.0))
        bar.set_fraction(0.0 if muted else frac)

        for widget in (icon_lbl, text_lbl, bar):
            ctx = widget.get_style_context()
            if muted:
                ctx.add_class("muted")
            else:
                ctx.remove_class("muted")

        bar_ctx = bar.get_style_context()
        if not muted and value > 100:
            bar_ctx.add_class("boost")
        else:
            bar_ctx.remove_class("boost")

        win.show_all()

        if hide_source_id[0] is not None:
            GLib.source_remove(hide_source_id[0])
        hide_source_id[0] = GLib.timeout_add(timeout_ms, do_hide)
        return False

    if SOCK_PATH.exists():
        try:
            SOCK_PATH.unlink()
        except OSError:
            pass

    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(SOCK_PATH))
    os.chmod(SOCK_PATH, 0o600)
    srv.listen(8)

    def serve() -> None:
        while True:
            try:
                conn, _ = srv.accept()
                with conn:
                    raw = conn.recv(4096)
                    if not raw:
                        continue
                    data = json.loads(raw.decode("utf-8", errors="ignore"))
                    GLib.idle_add(apply_payload, data)
            except OSError:
                break
            except Exception:
                continue

    t = threading.Thread(target=serve, daemon=True)
    t.start()

    def handle_term(_signum, _frame) -> None:
        try:
            srv.close()
        except OSError:
            pass
        try:
            SOCK_PATH.unlink(missing_ok=True)
        except OSError:
            pass
        Gtk.main_quit()

    signal.signal(signal.SIGTERM, handle_term)
    signal.signal(signal.SIGINT, handle_term)

    Gtk.main()
    return 0


def send_osd(payload: dict) -> int:
    data = json.dumps(payload).encode("utf-8")

    def _try_send() -> bool:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as cli:
                cli.settimeout(0.5)
                cli.connect(str(SOCK_PATH))
                cli.sendall(data)
            return True
        except OSError:
            return False

    if _try_send():
        return 0

    # Auto-start daemon if not running
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "--daemon"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    for _ in range(25):
        time.sleep(0.05)
        if _try_send():
            return 0
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Minimal Dark Glass Wayland OSD")
    parser.add_argument("--daemon", action="store_true", help="Run background OSD daemon")
    parser.add_argument("--icon", default="󰕾", help="Nerd Font glyph")
    parser.add_argument("--value", type=int, default=0, help="Percentage (0-150)")
    parser.add_argument("--label", default="", help="Right-side label text")
    parser.add_argument("--muted", action="store_true", help="Render muted state")
    parser.add_argument("--timeout", type=int, default=1600, help="Auto-hide ms")
    args = parser.parse_args()

    if args.daemon:
        return run_daemon()

    label = args.label or ("Muted" if args.muted else f"{args.value}%")
    return send_osd(
        {
            "icon": args.icon,
            "value": args.value,
            "label": label,
            "muted": args.muted,
            "timeout": args.timeout,
        }
    )


if __name__ == "__main__":
    raise SystemExit(main())
