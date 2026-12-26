#!/usr/bin/env python3
"""Minimal-dark GTK4 screen-share picker for xdg-desktop-portal-hyprland."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from common import apply_theme, clear_box, run_cmd  # noqa: E402


EXTRA_CSS = """
.preview-card {
  padding: 10px;
  border-radius: 13px;
}

.preview-frame {
  border-radius: 9px;
  border: 1px solid rgba(255, 255, 255, 0.10);
  background-color: rgba(0, 0, 0, 0.45);
}

.footer-bar {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px solid rgba(255, 255, 255, 0.08);
}

.region-card {
  padding: 26px 20px;
  border-radius: 13px;
}

.region-hero-icon {
  font-family: "JetBrainsMono Nerd Font Propo", "JetBrainsMono Nerd Font", monospace;
  font-size: 32px;
  margin-bottom: 6px;
}
"""


@dataclass
class MonitorInfo:
    name: str
    description: str
    width: int
    height: int
    refresh: int
    x: int
    y: int
    preview_path: str | None = None


@dataclass
class WindowEntry:
    handle_id: str
    app_class: str
    title: str


def fetch_monitors(tmp_dir: str) -> list[MonitorInfo]:
    rc, out, _ = run_cmd(["hyprctl", "monitors", "-j"], timeout=3.0)
    monitors: list[MonitorInfo] = []
    if rc != 0:
        return monitors
    try:
        raw = json.loads(out or "[]")
    except json.JSONDecodeError:
        return monitors

    for m in raw:
        name = m.get("name", "")
        if not name:
            continue
        preview_path: str | None = None
        img_file = os.path.join(tmp_dir, f"mon-{name}.png")
        grc, _, _ = run_cmd(["grim", "-o", name, "-s", "0.35", img_file], timeout=3.0)
        if grc == 0 and os.path.exists(img_file):
            preview_path = img_file

        monitors.append(
            MonitorInfo(
                name=name,
                description=m.get("description") or m.get("model") or name,
                width=int(m.get("width", 0)),
                height=int(m.get("height", 0)),
                refresh=int(round(float(m.get("refreshRate", 60.0)))),
                x=int(m.get("x", 0)),
                y=int(m.get("y", 0)),
                preview_path=preview_path,
            )
        )
    return monitors


def parse_window_list() -> list[WindowEntry]:
    raw = os.environ.get("XDPH_WINDOW_SHARING_LIST", "")
    windows: list[WindowEntry] = []

    if raw:
        sep = "[HA>]" if "[HA>]" in raw else "[HE>]"
        for chunk in raw.split(sep):
            if "[HC>]" not in chunk or "[HT>]" not in chunk:
                continue
            handle_id, rest = chunk.split("[HC>]", 1)
            app_class, title_rest = rest.split("[HT>]", 1)
            title = title_rest.split("[HE>]", 1)[0]
            handle_id = handle_id.strip()
            if not handle_id:
                continue
            windows.append(
                WindowEntry(
                    handle_id=handle_id,
                    app_class=app_class.strip() or "Application",
                    title=title.strip() or app_class.strip() or "Window",
                )
            )
        return windows

    # Fallback when launched standalone for preview/testing
    rc, out, _ = run_cmd(["hyprctl", "clients", "-j"], timeout=3.0)
    if rc == 0:
        try:
            for c in json.loads(out or "[]"):
                addr = str(c.get("address", "0"))
                try:
                    hid = str(int(addr, 16))
                except ValueError:
                    hid = addr
                cls = c.get("class") or "Application"
                title = c.get("title") or cls
                if cls == "org.hypr.sharepicker":
                    continue
                windows.append(WindowEntry(handle_id=hid, app_class=cls, title=title))
        except json.JSONDecodeError:
            pass
    return windows


def resolve_app_icon(app_class: str) -> Gtk.Widget:
    display = Gdk.Display.get_default()
    theme = Gtk.IconTheme.get_for_display(display) if display else None
    candidates = [
        app_class,
        app_class.lower(),
        app_class.split(".")[-1].lower(),
    ]
    if "chrome" in app_class.lower():
        candidates.append("google-chrome")
    if "obs" in app_class.lower():
        candidates.append("com.obsproject.Studio")
    if "kitty" in app_class.lower():
        candidates.append("kitty")
    if "code" in app_class.lower():
        candidates.append("visual-studio-code")

    if theme is not None:
        for name in candidates:
            if name and theme.has_icon(name):
                img = Gtk.Image.new_from_icon_name(name)
                img.set_pixel_size(24)
                return img

    fallback = Gtk.Label(label="󰖯")
    fallback.add_css_class("nerd-icon")
    fallback.set_size_request(24, 24)
    return fallback


class SharePickerApp(Adw.Application):
    def __init__(self, allow_token_default: bool, monitors: list[MonitorInfo], windows: list[WindowEntry]) -> None:
        super().__init__(
            application_id="org.hypr.sharepicker",
            flags=Gio.ApplicationFlags.NON_UNIQUE,
        )
        self.allow_token_default = allow_token_default
        self.monitors = monitors
        self.windows = windows
        self.selection: str | None = None
        self._tab = "screen"
        self._filter_text = ""
        self._seg_buttons: dict[str, Gtk.Button] = {}
        self.win: Gtk.ApplicationWindow | None = None

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        apply_theme()
        extra = Gtk.CssProvider()
        extra.load_from_string(EXTRA_CSS)
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display, extra, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1
            )

    def do_activate(self) -> None:
        win = Gtk.ApplicationWindow(application=self)
        win.set_title("Share Screen")
        win.set_decorated(False)
        win.set_resizable(False)
        win.set_default_size(520, 470)
        win.add_css_class("popup-window")
        self.win = win

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        win.add_controller(key_ctrl)

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.add_css_class("popup-root")
        win.set_child(root)

        # Header
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.add_css_class("popup-header")
        root.append(header)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        title_box.set_hexpand(True)
        header.append(title_box)

        title = Gtk.Label(label="Share Screen", xalign=0)
        title.add_css_class("popup-title")
        title_box.append(title)

        sub = Gtk.Label(label="Choose a display, window, or custom region", xalign=0)
        sub.add_css_class("popup-subtitle")
        title_box.append(sub)

        close_btn = Gtk.Button(label="󰅖")
        close_btn.add_css_class("icon-btn")
        close_btn.set_tooltip_text("Cancel (Esc)")
        close_btn.connect("clicked", lambda _b: self.quit())
        header.append(close_btn)

        # Segmented tabs
        seg_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        seg_bar.add_css_class("seg-bar")
        seg_bar.set_homogeneous(True)
        root.append(seg_bar)

        tab_specs = (
            ("screen", f"Display ({len(self.monitors)})"),
            ("window", f"Window ({len(self.windows)})"),
            ("region", "Region"),
        )
        for key, label in tab_specs:
            btn = Gtk.Button(label=label)
            btn.add_css_class("seg-btn")
            if key == self._tab:
                btn.add_css_class("active")
            btn.connect("clicked", lambda _b, k=key: self._select_tab(k))
            seg_bar.append(btn)
            self._seg_buttons[key] = btn

        # Optional search entry (shown on Window tab)
        self.search_entry = Gtk.Entry()
        self.search_entry.set_placeholder_text("Filter open windows…")
        self.search_entry.add_css_class("popup-entry")
        self.search_entry.set_margin_bottom(8)
        self.search_entry.set_visible(False)
        self.search_entry.connect("changed", self._on_search_changed)
        root.append(self.search_entry)

        # Scrollable content
        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root.append(scroller)

        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        scroller.set_child(self.content_box)

        # Footer
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        footer.add_css_class("footer-bar")
        root.append(footer)

        self.remember_switch = Gtk.Switch()
        self.remember_switch.set_active(self.allow_token_default)
        self.remember_switch.set_valign(Gtk.Align.CENTER)
        footer.append(self.remember_switch)

        rem_lbl = Gtk.Label(label="Remember choice", xalign=0)
        rem_lbl.add_css_class("item-sub")
        rem_lbl.set_hexpand(True)
        footer.append(rem_lbl)

        cancel_btn = Gtk.Button(label="Cancel")
        cancel_btn.add_css_class("pill-btn")
        cancel_btn.connect("clicked", lambda _b: self.quit())
        footer.append(cancel_btn)

        self._render()
        win.present()

    def _on_key_pressed(self, _ctrl, keyval: int, _keycode: int, _state) -> bool:
        if keyval == Gdk.KEY_Escape:
            self.quit()
            return True
        return False

    def _on_search_changed(self, entry: Gtk.Entry) -> None:
        self._filter_text = entry.get_text().strip().lower()
        self._render_windows()

    def _select_tab(self, key: str) -> None:
        self._tab = key
        for k, btn in self._seg_buttons.items():
            btn.remove_css_class("active")
            if k == key:
                btn.add_css_class("active")
        self.search_entry.set_visible(key == "window" and len(self.windows) > 4)
        self._render()

    def _flags(self) -> str:
        return "r" if self.remember_switch.get_active() else ""

    def _finish(self, sel_body: str) -> None:
        self.selection = f"[SELECTION]{self._flags()}/{sel_body}"
        self.quit()

    def _render(self) -> None:
        if self._tab == "screen":
            self._render_screens()
        elif self._tab == "window":
            self._render_windows()
        else:
            self._render_region()

    def _render_screens(self) -> None:
        clear_box(self.content_box)
        if not self.monitors:
            empty = Gtk.Label(label="No displays detected")
            empty.add_css_class("empty-state")
            self.content_box.append(empty)
            return

        for mon in self.monitors:
            btn = Gtk.Button()
            btn.add_css_class("row-button")
            btn.add_css_class("preview-card")
            btn.connect("clicked", lambda _b, m=mon: self._finish(f"screen:{m.name}"))

            vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=9)
            btn.set_child(vbox)

            if mon.preview_path and os.path.exists(mon.preview_path):
                frame = Gtk.Box()
                frame.add_css_class("preview-frame")
                frame.set_overflow(Gtk.Overflow.HIDDEN)
                frame.set_halign(Gtk.Align.FILL)
                pic = Gtk.Picture.new_for_filename(mon.preview_path)
                pic.set_content_fit(Gtk.ContentFit.COVER)
                pic.set_size_request(-1, 215)
                pic.set_hexpand(True)
                frame.append(pic)
                vbox.append(frame)

            meta = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            vbox.append(meta)

            icon = Gtk.Label(label="󰍹")
            icon.add_css_class("nerd-icon")
            meta.append(icon)

            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            info.set_hexpand(True)
            meta.append(info)

            name_lbl = Gtk.Label(label=f"Display {mon.name}", xalign=0)
            name_lbl.add_css_class("item-title")
            info.append(name_lbl)

            sub_lbl = Gtk.Label(
                label=f"{mon.width} × {mon.height} · {mon.refresh} Hz · {mon.description}",
                xalign=0,
            )
            sub_lbl.add_css_class("item-sub")
            sub_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            info.append(sub_lbl)

            share_badge = Gtk.Label(label="Share")
            share_badge.add_css_class("badge")
            share_badge.set_valign(Gtk.Align.CENTER)
            meta.append(share_badge)

            self.content_box.append(btn)

    def _render_windows(self) -> None:
        clear_box(self.content_box)
        filtered = [
            w
            for w in self.windows
            if not self._filter_text
            or self._filter_text in w.title.lower()
            or self._filter_text in w.app_class.lower()
        ]
        if not filtered:
            empty = Gtk.Label(label="No matching windows")
            empty.add_css_class("empty-state")
            self.content_box.append(empty)
            return

        for w in filtered:
            btn = Gtk.Button()
            btn.add_css_class("row-button")
            btn.connect("clicked", lambda _b, win_entry=w: self._finish(f"window:{win_entry.handle_id}"))

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            btn.set_child(row)

            row.append(resolve_app_icon(w.app_class))

            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            info.set_hexpand(True)
            row.append(info)

            title_lbl = Gtk.Label(label=w.title, xalign=0)
            title_lbl.add_css_class("item-title")
            title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            info.append(title_lbl)

            cls_lbl = Gtk.Label(label=w.app_class, xalign=0)
            cls_lbl.add_css_class("item-sub")
            cls_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            info.append(cls_lbl)

            self.content_box.append(btn)

    def _render_region(self) -> None:
        clear_box(self.content_box)
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("card")
        card.add_css_class("region-card")
        card.set_valign(Gtk.Align.CENTER)
        card.set_vexpand(True)

        hero = Gtk.Label(label="󰆞")
        hero.add_css_class("region-hero-icon")
        card.append(hero)

        heading = Gtk.Label(label="Share a custom region")
        heading.add_css_class("item-title")
        card.append(heading)

        desc = Gtk.Label(label="Click below, then drag across any area of your screen.")
        desc.add_css_class("item-sub")
        desc.set_wrap(True)
        desc.set_justify(Gtk.Justification.CENTER)
        card.append(desc)

        btn = Gtk.Button(label="Select Region")
        btn.add_css_class("pill-btn")
        btn.add_css_class("primary")
        btn.set_halign(Gtk.Align.CENTER)
        btn.set_margin_top(8)
        btn.connect("clicked", lambda _b: self._pick_region())
        card.append(btn)

        self.content_box.append(card)

    def _pick_region(self) -> None:
        if self.win is not None:
            self.win.set_visible(False)
        GLib.timeout_add(120, self._run_slurp)

    def _run_slurp(self) -> bool:
        proc = subprocess.run(
            ["slurp", "-b", "00000066", "-c", "d0d2cfcc", "-w", "2", "-f", "%o %x %y %w %h"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            parts = proc.stdout.strip().split()
            if len(parts) == 5:
                out_name, x, y, w, h = parts
                self._finish(f"region:{out_name}@{x},{y},{w},{h}")
                return False
        if self.win is not None:
            self.win.set_visible(True)
        return False


def main() -> int:
    allow_token = "--allow-token" in sys.argv[1:]
    with tempfile.TemporaryDirectory(prefix="hypr-share-picker-") as tmp_dir:
        monitors = fetch_monitors(tmp_dir)
        windows = parse_window_list()
        app = SharePickerApp(allow_token, monitors, windows)
        app.run([])
        if app.selection:
            sys.stdout.write(app.selection + "\n")
            sys.stdout.flush()
            return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
