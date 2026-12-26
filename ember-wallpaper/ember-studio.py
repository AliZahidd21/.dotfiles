#!/usr/bin/env python3
"""
Ember Studio — Real-time GTK4 control panel for ember-wallpaper.
Edits preset.json atomically so the live Hyprland wallpaper updates smoothly as you drag sliders.
"""

import copy
import json
import os
import subprocess
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk

BASE_DIR = "/home/alii/ember-wallpaper"
PRESET_PATH = os.path.join(BASE_DIR, "preset.json")
TOGGLE_SCRIPT = os.path.join(BASE_DIR, "ember-toggle.sh")

DEFAULTS = {
    "colorA": "#ff2d1a",
    "colorB": "#ff9a1f",
    "colorC": "#fff0b0",
    "shellRadius": 4.0,
    "shellSpread": 3.0,
    "spring": 2.0,
    "damping": 2.0,
    "swirl": 3.0,
    "turbulence": 4.5,
    "noiseScale": 0.65,
    "flowSpeed": 0.5,
    "impulse": 6.0,
    "particleSize": 0.04,
    "glow": 0.24,
    "colorShift": 0.0,
    "bloomStrength": 1.6,
    "bloomThreshold": 0.55,
    "camDistance": 18.0,
    "camHeight": 2.2,
    "orbitSpeed": 0.06,
    "centerY": -0.6,
    "verticalBias": 0.48,
}

# (key, label, min, max, step, digits)
SECTIONS = [
    (
        "Camera",
        True,
        [
            ("camDistance", "Zoom / Distance", 6.0, 40.0, 0.25, 2),
            ("centerY", "Vertical Position", -8.0, 8.0, 0.1, 2),
            ("camHeight", "Camera Tilt / Height", -10.0, 10.0, 0.1, 2),
            ("orbitSpeed", "Orbit Speed", 0.0, 0.50, 0.005, 3),
        ],
    ),
    (
        "Shape",
        True,
        [
            ("shellRadius", "Shell Radius", 1.0, 10.0, 0.1, 2),
            ("shellSpread", "Shell Thickness", 0.1, 6.0, 0.1, 2),
            ("verticalBias", "Bottom Weight (Bowl)", -1.0, 1.0, 0.02, 2),
            ("spring", "Restoring Force", 0.2, 6.0, 0.05, 2),
            ("damping", "Damping", 0.3, 6.0, 0.05, 2),
        ],
    ),
    (
        "Motion",
        True,
        [
            ("swirl", "Swirl", 0.0, 8.0, 0.05, 2),
            ("turbulence", "Turbulence", 0.0, 10.0, 0.05, 2),
            ("noiseScale", "Turbulence Scale", 0.10, 2.00, 0.02, 2),
            ("flowSpeed", "Flow Speed", 0.0, 2.50, 0.02, 2),
            ("impulse", "Beat Impulse", 0.0, 20.0, 0.2, 1),
        ],
    ),
    (
        "Look & Glow",
        True,
        [
            ("glow", "Brightness (Glow)", 0.04, 1.00, 0.01, 2),
            ("particleSize", "Particle Size", 0.015, 0.120, 0.002, 3),
            ("colorShift", "Color Shift", -0.50, 0.50, 0.01, 2),
        ],
    ),
    (
        "Bloom",
        True,
        [
            ("bloomStrength", "Bloom Strength", 0.0, 3.50, 0.05, 2),
            ("bloomThreshold", "Bloom Threshold", 0.10, 1.60, 0.02, 2),
        ],
    ),
]

CSS = """
window {
    background-color: #0e1015;
    color: #eceff4;
}
.header-bar {
    background-color: #141720;
    border-bottom: 1px solid #242938;
    padding: 8px 12px;
}
.title-label {
    font-weight: 700;
    font-size: 15px;
    color: #fff0b0;
}
.subtitle-label {
    font-size: 11px;
    color: #939bb0;
}
.section-card {
    background-color: #151822;
    border: 1px solid #232838;
    border-radius: 10px;
    padding: 8px 12px;
}
expander > title {
    font-weight: 600;
    font-size: 13px;
    color: #ff9a1f;
}
.param-label {
    font-size: 12px;
    color: #cdd4e3;
}
.param-value {
    font-family: monospace;
    font-size: 12px;
    color: #fff0b0;
}
scale trough {
    background-color: #252b3b;
    min-height: 5px;
    border-radius: 4px;
}
scale highlight {
    background-image: linear-gradient(90deg, #ff2d1a, #ff9a1f);
    border-radius: 4px;
}
scale slider {
    background-color: #fff0b0;
    border: 2px solid #ff6a18;
    min-width: 14px;
    min-height: 14px;
    border-radius: 99px;
}
button {
    background-color: #1d2230;
    color: #e5e9f0;
    border: 1px solid #2f364b;
    border-radius: 8px;
    padding: 5px 10px;
    font-size: 12px;
}
button:hover {
    background-color: #272e40;
    border-color: #ff9a1f;
}
button.accent {
    background-image: linear-gradient(135deg, #d9381e, #e87e14);
    color: #ffffff;
    border: none;
    font-weight: 600;
}
button.danger {
    background-color: #2a191c;
    border-color: #6b2b33;
    color: #ffb3b8;
}
.status-ok {
    color: #7ee787;
    font-size: 11px;
}
.status-off {
    color: #f87171;
    font-size: 11px;
}
"""


def rgba_from_hex(hex_str: str) -> Gdk.RGBA:
    rgba = Gdk.RGBA()
    if not rgba.parse(hex_str):
        rgba.parse("#ff9a1f")
    return rgba


def hex_from_rgba(rgba: Gdk.RGBA) -> str:
    r = max(0, min(255, int(round(rgba.red * 255))))
    g = max(0, min(255, int(round(rgba.green * 255))))
    b = max(0, min(255, int(round(rgba.blue * 255))))
    return f"#{r:02x}{g:02x}{b:02x}"


class EmberStudioWindow(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Ember Studio")
        self.set_default_size(380, 780)
        self.set_size_request(340, 500)

        self.preset_path = PRESET_PATH
        self.data = {}
        self.saved_snapshot = {}
        self.base_bindings = []
        self.audio_gain_scale = 1.0
        self._updating_ui = False
        self._write_timer_id = None

        self.scales = {}
        self.val_labels = {}
        self.color_btns = {}
        self.color_entries = {}

        self._load_file(self.preset_path)
        self._build_ui()
        self._sync_ui_from_data()
        self._refresh_status()
        GLib.timeout_add(1500, self._refresh_status)

    def _load_file(self, path: str):
        try:
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
        except Exception:
            loaded = {"v": 1, "id": "swarm.ember", "name": "Ember", "scene": "particle-swarm", "params": {}, "bindings": []}

        params = dict(DEFAULTS)
        params.update(loaded.get("params", {}))
        loaded["params"] = params
        if "bindings" not in loaded:
            loaded["bindings"] = []

        self.data = loaded
        self.saved_snapshot = copy.deepcopy(loaded)
        self.base_bindings = copy.deepcopy(loaded["bindings"])
        self.audio_gain_scale = 1.0

    def _schedule_write(self):
        if self._write_timer_id is not None:
            return
        self._write_timer_id = GLib.timeout_add(30, self._flush_write)

    def _flush_write(self):
        self._write_timer_id = None
        tmp_path = self.preset_path + ".tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
                f.write("\n")
            os.replace(tmp_path, self.preset_path)
        except Exception as e:
            print(f"[ember-studio] Failed writing preset: {e}", file=sys.stderr)
        return False

    def _build_ui(self):
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_child(root)

        # Header
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.add_css_class("header-bar")

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        title_box.set_hexpand(True)
        lbl_title = Gtk.Label(label="Ember Studio", xalign=0)
        lbl_title.add_css_class("title-label")
        self.lbl_status = Gtk.Label(label="Checking wallpaper...", xalign=0)
        self.lbl_status.add_css_class("subtitle-label")
        title_box.append(lbl_title)
        title_box.append(self.lbl_status)
        header.append(title_box)

        btn_live = Gtk.Button(label="Live")
        btn_live.set_tooltip_text("Run wallpaper with live system audio")
        btn_live.add_css_class("accent")
        btn_live.connect("clicked", lambda _: self._run_toggle("start"))
        header.append(btn_live)

        btn_demo = Gtk.Button(label="Demo")
        btn_demo.set_tooltip_text("Run wallpaper with synthetic 124 BPM beat")
        btn_demo.connect("clicked", lambda _: self._run_toggle("demo"))
        header.append(btn_demo)

        btn_stop = Gtk.Button(label="Stop")
        btn_stop.set_tooltip_text("Stop Ember and restore previous mpvpaper")
        btn_stop.add_css_class("danger")
        btn_stop.connect("clicked", lambda _: self._run_toggle("stop"))
        header.append(btn_stop)

        root.append(header)

        # Scrollable controls body
        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root.append(scroll)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        body.set_margin_top(10)
        body.set_margin_bottom(10)
        body.set_margin_start(10)
        body.set_margin_end(10)
        scroll.set_child(body)

        # Parameter slider sections
        for title, expanded, items in SECTIONS:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.add_css_class("section-card")

            exp = Gtk.Expander(label=title)
            exp.set_expanded(expanded)
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            inner.set_margin_top(6)
            exp.set_child(inner)

            for key, label, vmin, vmax, step, digits in items:
                inner.append(self._make_slider_row(key, label, vmin, vmax, step, digits))

            if title == "Look & Glow":
                inner.append(self._make_color_section())

            card.append(exp)
            body.append(card)

        # Audio Reactivity master scale card
        audio_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        audio_card.add_css_class("section-card")
        audio_exp = Gtk.Expander(label="Audio Reactivity")
        audio_exp.set_expanded(True)
        audio_inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        audio_inner.set_margin_top(6)
        audio_exp.set_child(audio_inner)

        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        l = Gtk.Label(label="Reactivity Multiplier", xalign=0)
        l.set_hexpand(True)
        l.add_css_class("param-label")
        self.lbl_audio_scale = Gtk.Label(label="100%", xalign=1)
        self.lbl_audio_scale.add_css_class("param-value")
        top.append(l)
        top.append(self.lbl_audio_scale)
        row.append(top)

        adj = Gtk.Adjustment(value=1.0, lower=0.0, upper=2.5, step_increment=0.05, page_increment=0.1)
        sc = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
        sc.set_draw_value(False)
        sc.connect("value-changed", self._on_audio_scale_changed)
        self.audio_scale_widget = sc
        row.append(sc)
        audio_inner.append(row)

        audio_card.append(audio_exp)
        body.append(audio_card)

        # Footer buttons
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        footer.add_css_class("header-bar")

        btn_save = Gtk.Button(label="Save")
        btn_save.add_css_class("accent")
        btn_save.set_hexpand(True)
        btn_save.connect("clicked", self._on_save)
        footer.append(btn_save)

        btn_revert = Gtk.Button(label="Revert")
        btn_revert.set_hexpand(True)
        btn_revert.connect("clicked", self._on_revert)
        footer.append(btn_revert)

        btn_import = Gtk.Button(label="Import")
        btn_import.set_hexpand(True)
        btn_import.connect("clicked", self._on_import)
        footer.append(btn_import)

        btn_export = Gtk.Button(label="Export")
        btn_export.set_hexpand(True)
        btn_export.connect("clicked", self._on_export)
        footer.append(btn_export)

        root.append(footer)

    def _make_slider_row(self, key, label, vmin, vmax, step, digits):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        lbl = Gtk.Label(label=label, xalign=0)
        lbl.set_hexpand(True)
        lbl.add_css_class("param-label")
        val_lbl = Gtk.Label(label="", xalign=1)
        val_lbl.add_css_class("param-value")
        top.append(lbl)
        top.append(val_lbl)
        box.append(top)

        adj = Gtk.Adjustment(value=vmin, lower=vmin, upper=vmax, step_increment=step, page_increment=step * 5)
        scale = Gtk.Scale(orientation=Gtk.Orientation.HORIZONTAL, adjustment=adj)
        scale.set_draw_value(False)
        scale.connect("value-changed", self._on_slider_changed, key, digits)
        box.append(scale)

        self.scales[key] = (scale, digits)
        self.val_labels[key] = val_lbl
        return box

    def _make_color_section(self):
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        box.set_margin_top(6)
        for key, title in [("colorA", "Color A"), ("colorB", "Color B"), ("colorC", "Color C")]:
            col_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            col_box.set_hexpand(True)
            lbl = Gtk.Label(label=title, xalign=0.5)
            lbl.add_css_class("param-label")
            col_box.append(lbl)

            dlg = Gtk.ColorDialog(title=f"Pick {title}")
            btn = Gtk.ColorDialogButton(dialog=dlg)
            btn.connect("notify::rgba", self._on_color_picked, key)
            col_box.append(btn)

            entry = Gtk.Entry()
            entry.set_max_length(7)
            entry.set_width_chars(8)
            entry.connect("activate", self._on_color_entry, key)
            col_box.append(entry)

            self.color_btns[key] = btn
            self.color_entries[key] = entry
            box.append(col_box)
        return box

    def _sync_ui_from_data(self):
        self._updating_ui = True
        params = self.data["params"]
        for key, (scale, digits) in self.scales.items():
            val = float(params.get(key, DEFAULTS[key]))
            adj = scale.get_adjustment()
            if val < adj.get_lower():
                adj.set_lower(val)
            if val > adj.get_upper():
                adj.set_upper(val)
            scale.set_value(val)
            self.val_labels[key].set_text(f"{val:.{digits}f}")

        for key in ("colorA", "colorB", "colorC"):
            hx = str(params.get(key, DEFAULTS[key]))
            self.color_btns[key].set_rgba(rgba_from_hex(hx))
            self.color_entries[key].set_text(hx)

        self.audio_scale_widget.set_value(self.audio_gain_scale)
        self.lbl_audio_scale.set_text(f"{int(round(self.audio_gain_scale * 100))}%")
        self._updating_ui = False

    def _on_slider_changed(self, scale, key, digits):
        if self._updating_ui:
            return
        val = round(scale.get_value(), digits)
        self.data["params"][key] = val
        self.val_labels[key].set_text(f"{val:.{digits}f}")
        self._schedule_write()

    def _on_color_picked(self, btn, _pspec, key):
        if self._updating_ui:
            return
        hx = hex_from_rgba(btn.get_rgba())
        self.data["params"][key] = hx
        self._updating_ui = True
        self.color_entries[key].set_text(hx)
        self._updating_ui = False
        self._schedule_write()

    def _on_color_entry(self, entry, key):
        if self._updating_ui:
            return
        hx = entry.get_text().strip()
        rgba = Gdk.RGBA()
        if rgba.parse(hx):
            norm = hex_from_rgba(rgba)
            self.data["params"][key] = norm
            self._updating_ui = True
            self.color_btns[key].set_rgba(rgba)
            entry.set_text(norm)
            self._updating_ui = False
            self._schedule_write()

    def _on_audio_scale_changed(self, scale):
        if self._updating_ui:
            return
        s = round(scale.get_value(), 2)
        self.audio_gain_scale = s
        self.lbl_audio_scale.set_text(f"{int(round(s * 100))}%")
        scaled = []
        for b in self.base_bindings:
            nb = dict(b)
            nb["gain"] = round(float(b.get("gain", 0.0)) * s, 4)
            scaled.append(nb)
        self.data["bindings"] = scaled
        self._schedule_write()

    def _on_save(self, _btn):
        self._flush_write()
        self.saved_snapshot = copy.deepcopy(self.data)
        self.base_bindings = copy.deepcopy(self.data["bindings"])
        self.audio_gain_scale = 1.0
        self._sync_ui_from_data()
        self.lbl_status.set_text("Saved preset.json")

    def _on_revert(self, _btn):
        self.data = copy.deepcopy(self.saved_snapshot)
        self.base_bindings = copy.deepcopy(self.data["bindings"])
        self.audio_gain_scale = 1.0
        self._sync_ui_from_data()
        self._flush_write()
        self.lbl_status.set_text("Reverted to last saved preset")

    def _on_import(self, _btn):
        dlg = Gtk.FileDialog(title="Import SoundViz Preset JSON")
        f = Gtk.FileFilter()
        f.set_name("JSON files")
        f.add_pattern("*.json")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(f)
        dlg.set_filters(filters)
        dlg.open(self, None, self._on_import_done)

    def _on_import_done(self, dlg, result):
        try:
            gfile = dlg.open_finish(result)
            if gfile:
                self._load_file(gfile.get_path())
                self._sync_ui_from_data()
                self._flush_write()
                self.lbl_status.set_text(f"Imported {os.path.basename(gfile.get_path())}")
        except Exception:
            pass

    def _on_export(self, _btn):
        dlg = Gtk.FileDialog(title="Export SoundViz Preset JSON")
        dlg.set_initial_name("ember-preset.json")
        dlg.save(self, None, self._on_export_done)

    def _on_export_done(self, dlg, result):
        try:
            gfile = dlg.save_finish(result)
            if gfile:
                with open(gfile.get_path(), "w", encoding="utf-8") as f:
                    json.dump(self.data, f, indent=2)
                    f.write("\n")
                self.lbl_status.set_text(f"Exported {os.path.basename(gfile.get_path())}")
        except Exception:
            pass

    def _run_toggle(self, mode: str):
        subprocess.Popen([TOGGLE_SCRIPT, mode], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        GLib.timeout_add(600, self._refresh_status)

    def _refresh_status(self):
        res = subprocess.run(["pgrep", "-x", "ember-wallpaper"], stdout=subprocess.DEVNULL)
        if res.returncode == 0:
            self.lbl_status.set_text("● Live on desktop (auto-syncing)")
            self.lbl_status.remove_css_class("status-off")
            self.lbl_status.add_css_class("status-ok")
        else:
            self.lbl_status.set_text("○ Wallpaper stopped (click Live or Demo)")
            self.lbl_status.remove_css_class("status-ok")
            self.lbl_status.add_css_class("status-off")
        return True


class EmberStudioApp(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="co.soundviz.emberstudio")

    def do_activate(self):
        prov = Gtk.CssProvider()
        try:
            prov.load_from_string(CSS)
        except AttributeError:
            prov.load_from_data(CSS.encode("utf-8"))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        win = self.props.active_window
        if not win:
            win = EmberStudioWindow(self)
        win.present()


if __name__ == "__main__":
    app = EmberStudioApp()
    sys.exit(app.run(sys.argv))
