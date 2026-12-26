#!/usr/bin/env python3
"""Fullscreen Wayland overlay layer that Hyprland live-blurs beneath hyprlock."""

import argparse
import signal
import sys

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GtkLayerShell", "0.1")

from gi.repository import Gdk, Gtk, GtkLayerShell


def create_overlay_window(monitor: Gdk.Monitor, alpha: float) -> Gtk.Window:
    win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
    win.set_app_paintable(True)
    win.set_decorated(False)

    screen = win.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None and screen.is_composited():
        win.set_visual(visual)

    GtkLayerShell.init_for_window(win)
    GtkLayerShell.set_layer(win, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_namespace(win, "hyprlock-blur")
    GtkLayerShell.set_monitor(win, monitor)
    GtkLayerShell.set_exclusive_zone(win, -1)
    GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.NONE)

    for edge in (
        GtkLayerShell.Edge.TOP,
        GtkLayerShell.Edge.BOTTOM,
        GtkLayerShell.Edge.LEFT,
        GtkLayerShell.Edge.RIGHT,
    ):
        GtkLayerShell.set_anchor(win, edge, True)

    def on_draw(_widget: Gtk.Widget, cr: cairo.Context) -> bool:
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0.05, 0.055, 0.055, alpha)
        cr.paint()
        return False

    win.connect("draw", on_draw)
    win.show_all()
    return win


def main() -> int:
    parser = argparse.ArgumentParser(description="Live blur overlay for hyprlock")
    parser.add_argument(
        "--alpha",
        type=float,
        default=0.38,
        help="Dark frosted tint alpha (0.01 - 1.0, default: 0.38)",
    )
    args = parser.parse_args()
    alpha = max(0.01, min(1.0, args.alpha))

    Gtk.init(sys.argv)
    display = Gdk.Display.get_default()
    if display is None:
        return 1

    windows = []
    for idx in range(display.get_n_monitors()):
        monitor = display.get_monitor(idx)
        if monitor is not None:
            windows.append(create_overlay_window(monitor, alpha))

    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    Gtk.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
