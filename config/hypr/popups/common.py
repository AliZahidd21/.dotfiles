"""Shared GTK4 minimal-dark Wallust theming and popup window base."""

from __future__ import annotations

import os
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

WALLUST_CSS = Path.home() / ".config/waybar/wallust/colors-waybar.css"


def _hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.strip().lstrip("#")
    if len(value) == 3:
        value = "".join(c * 2 for c in value)
    if len(value) != 6:
        return (45, 45, 44)
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def _mix(c1: tuple[int, int, int], c2: tuple[int, int, int], ratio: float) -> tuple[int, int, int]:
    """Mix c1 towards c2 by ratio (0.0 = c1, 1.0 = c2)."""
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
        "color12": "#51544E",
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

    cc_bg = _rgba(_mix(bg, (9, 9, 11), 0.72), 0.95)
    surface = _rgba(_mix(bg, (22, 22, 26), 0.56), 0.92)
    surface_hover = _rgba(_mix(bg, (35, 35, 41), 0.45), 0.96)
    surface_deep = _rgba(_mix(bg, (7, 7, 9), 0.78), 0.96)

    accent_rgb = _mix(c14, fg, 0.28)
    accent = _rgb(accent_rgb)
    accent_soft = _rgba(accent_rgb, 0.20)
    accent_soft_hover = _rgba(accent_rgb, 0.30)
    accent_border = _rgba(accent_rgb, 0.52)

    border_subtle = _rgba(fg, 0.08)
    border_strong = _rgba(fg, 0.15)

    ink_primary = _rgb(_mix(fg, (255, 255, 255), 0.35))
    ink_secondary = _rgba(fg, 0.76)
    ink_muted = _rgba(fg, 0.48)

    green = "#4ade80"
    green_soft = "rgba(74, 222, 128, 0.16)"
    danger = "#f87171"
    danger_soft = "rgba(248, 113, 113, 0.16)"

    return f"""
window.popup-window {{
  background-color: {cc_bg};
  color: {ink_primary};
  border: 1px solid {border_strong};
  border-radius: 16px;
  font-family: "Lato", "Cantarell", "JetBrainsMono Nerd Font Propo", sans-serif;
  font-size: 13px;
}}

.popup-root {{
  padding: 14px;
}}

.popup-header {{
  margin-bottom: 10px;
}}

.popup-title {{
  font-size: 15px;
  font-weight: 700;
  color: {ink_primary};
}}

.popup-subtitle {{
  font-size: 11.5px;
  font-weight: 500;
  color: {ink_muted};
}}

.nerd-icon {{
  font-family: "JetBrainsMono Nerd Font Propo", "JetBrainsMono Nerd Font", monospace;
}}

.section-label {{
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.4px;
  color: {ink_muted};
  margin: 10px 4px 5px 4px;
}}

.card {{
  background-color: {surface};
  border: 1px solid {border_subtle};
  border-radius: 12px;
  padding: 9px 11px;
}}

.card-active {{
  background-color: {accent_soft};
  border: 1px solid {accent_border};
  border-radius: 12px;
  padding: 9px 11px;
}}

.row-button {{
  background-color: {surface};
  border: 1px solid {border_subtle};
  border-radius: 11px;
  padding: 8px 11px;
  color: {ink_primary};
  transition: background-color 140ms ease, border-color 140ms ease;
}}

.row-button:hover {{
  background-color: {surface_hover};
  border-color: {border_strong};
}}

.row-button-active {{
  background-color: {accent_soft};
  border: 1px solid {accent_border};
  border-radius: 11px;
  padding: 8px 11px;
  color: {ink_primary};
  transition: background-color 140ms ease, border-color 140ms ease;
}}

.row-button-active:hover {{
  background-color: {accent_soft_hover};
}}

.icon-btn {{
  font-family: "JetBrainsMono Nerd Font Propo", "JetBrainsMono Nerd Font", monospace;
  font-size: 14px;
  background-color: {surface};
  border: 1px solid {border_subtle};
  border-radius: 9px;
  min-width: 30px;
  min-height: 30px;
  padding: 0 8px;
  color: {ink_secondary};
  transition: background-color 140ms ease, color 140ms ease, border-color 140ms ease;
}}

.icon-btn:hover {{
  background-color: {surface_hover};
  border-color: {border_strong};
  color: {ink_primary};
}}

.icon-btn.active {{
  background-color: {accent_soft};
  border-color: {accent_border};
  color: {ink_primary};
}}

.pill-btn {{
  font-size: 11.5px;
  font-weight: 600;
  background-color: transparent;
  border: 1px solid {border_subtle};
  border-radius: 8px;
  padding: 3px 9px;
  min-height: 24px;
  color: {ink_secondary};
  transition: background-color 140ms ease, color 140ms ease, border-color 140ms ease;
}}

.pill-btn:hover {{
  background-color: {surface_hover};
  border-color: {border_strong};
  color: {ink_primary};
}}

.pill-btn.primary {{
  background-color: {accent_soft};
  border-color: {accent_border};
  color: {ink_primary};
}}

.pill-btn.primary:hover {{
  background-color: {accent_soft_hover};
}}

.pill-btn.danger:hover {{
  background-color: {danger_soft};
  border-color: rgba(248, 113, 113, 0.45);
  color: {danger};
}}

.badge {{
  font-size: 10.5px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 999px;
  background-color: {_rgba(fg, 0.08)};
  color: {ink_secondary};
}}

.badge-connected {{
  font-size: 10.5px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: 999px;
  background-color: {green_soft};
  color: {green};
}}

.item-title {{
  font-size: 13px;
  font-weight: 600;
  color: {ink_primary};
}}

.item-sub {{
  font-size: 11.5px;
  font-weight: 400;
  color: {ink_muted};
}}

.status-banner {{
  font-size: 11.5px;
  font-weight: 500;
  color: {ink_secondary};
  background-color: {surface_deep};
  border: 1px solid {border_subtle};
  border-radius: 9px;
  padding: 6px 10px;
  margin-bottom: 6px;
}}

.status-banner.error {{
  color: {danger};
  background-color: {danger_soft};
  border-color: rgba(248, 113, 113, 0.40);
}}

.empty-state {{
  font-size: 12.5px;
  color: {ink_muted};
  padding: 24px 8px;
}}

.seg-bar {{
  background-color: {surface_deep};
  border: 1px solid {border_subtle};
  border-radius: 11px;
  padding: 3px;
  margin-bottom: 10px;
}}

.seg-btn {{
  font-size: 12px;
  font-weight: 600;
  color: {ink_muted};
  background-color: transparent;
  border: none;
  border-radius: 8px;
  padding: 5px 10px;
  min-height: 26px;
  transition: background-color 140ms ease, color 140ms ease;
}}

.seg-btn:hover {{
  color: {ink_primary};
}}

.seg-btn.active {{
  background-color: {surface_hover};
  color: {ink_primary};
}}

switch {{
  min-width: 40px;
  min-height: 22px;
  border-radius: 999px;
  background-color: {_rgba(fg, 0.14)};
  border: 1px solid {border_subtle};
}}

switch:checked {{
  background-color: {accent};
  border-color: {accent_border};
}}

switch > slider {{
  min-width: 16px;
  min-height: 16px;
  margin: 2px;
  border-radius: 999px;
  background-color: {ink_primary};
}}

scale trough {{
  min-height: 6px;
  border-radius: 999px;
  background-color: {_rgba(fg, 0.12)};
}}

scale highlight {{
  min-height: 6px;
  border-radius: 999px;
  background-color: {accent};
}}

scale slider {{
  min-width: 14px;
  min-height: 14px;
  margin: -4px 0;
  border-radius: 999px;
  background-color: {ink_primary};
}}

entry.popup-entry {{
  background-color: {surface_deep};
  color: {ink_primary};
  caret-color: {ink_primary};
  border: 1px solid {border_strong};
  border-radius: 9px;
  padding: 6px 10px;
  min-height: 32px;
  font-size: 12.5px;
}}

entry.popup-entry:focus-within {{
  border-color: {accent_border};
}}

scrolledwindow scrollbar slider {{
  min-width: 4px;
  border-radius: 999px;
  background-color: {_rgba(fg, 0.18)};
}}

scrolledwindow scrollbar slider:hover {{
  background-color: {_rgba(fg, 0.32)};
}}
"""


def apply_theme() -> None:
    provider = Gtk.CssProvider()
    provider.load_from_string(build_css())
    display = Gdk.Display.get_default()
    if display is not None:
        Gtk.StyleContext.add_provider_for_display(
            display,
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )


def run_cmd(args: list[str], timeout: float = 15.0) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)


def run_async(fn: Callable[[], object], on_done: Callable[[object], None]) -> None:
    def _worker() -> None:
        result = fn()
        GLib.idle_add(on_done, result)

    threading.Thread(target=_worker, daemon=True).start()


def clear_box(box: Gtk.Box) -> None:
    child = box.get_first_child()
    while child is not None:
        nxt = child.get_next_sibling()
        box.remove(child)
        child = nxt


class PopupApp(Adw.Application):
    """Base single-window frameless GTK4 popup with Esc & focus-out dismiss."""

    def __init__(self, app_id: str, width: int = 360, height: int = 460) -> None:
        super().__init__(application_id=app_id)
        self.popup_width = width
        self.popup_height = height
        self.win: Gtk.ApplicationWindow | None = None
        self._opened_at = 0.0
        self.dismiss_on_blur = True

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        style_mgr = Adw.StyleManager.get_default()
        style_mgr.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        apply_theme()

    def create_window(self, title: str) -> Gtk.ApplicationWindow:
        win = Gtk.ApplicationWindow(application=self)
        win.set_title(title)
        win.set_decorated(False)
        win.set_resizable(False)
        win.set_default_size(self.popup_width, self.popup_height)
        win.add_css_class("popup-window")

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        win.add_controller(key_ctrl)

        self._opened_at = time.monotonic()
        win.connect("notify::is-active", self._on_active_changed)
        self.win = win
        return win

    def _on_key_pressed(self, _ctrl, keyval: int, _keycode: int, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            self.quit()
            return True
        return False

    def _on_active_changed(self, win: Gtk.ApplicationWindow, _pspec) -> None:
        if not self.dismiss_on_blur:
            return
        if not win.is_active() and (time.monotonic() - self._opened_at) > 0.45:
            GLib.timeout_add(120, self._check_close_on_blur)

    def _check_close_on_blur(self) -> bool:
        if self.dismiss_on_blur and self.win is not None and not self.win.is_active():
            self.quit()
        return False
