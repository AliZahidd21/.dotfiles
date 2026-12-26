#!/usr/bin/env python3
"""Minimal-dark GTK4 Audio popup manager backed by PipeWire (pactl)."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass

from gi.repository import Gtk, Pango

from common import PopupApp, clear_box, run_async, run_cmd


@dataclass
class AudioDevice:
    name: str
    label: str
    subtitle: str
    icon: str
    volume: int
    muted: bool
    is_default: bool


@dataclass
class AppStream:
    index: int
    name: str
    media: str
    volume: int
    muted: bool


def _parse_volume(vol_obj: dict) -> int:
    if not isinstance(vol_obj, dict) or not vol_obj:
        return 0
    vals: list[int] = []
    for ch in vol_obj.values():
        pct = str(ch.get("value_percent", "0%")).rstrip("%").strip()
        try:
            vals.append(int(pct))
        except ValueError:
            pass
    return round(sum(vals) / len(vals)) if vals else 0


def _friendly_device_label(item: dict) -> tuple[str, str, str]:
    props = item.get("properties", {}) or {}
    bus = props.get("device.bus", "")
    icon_name = props.get("device.icon_name", "")
    nick = props.get("node.nick", "")
    dev_desc = props.get("device.description", "")
    desc = item.get("description", "")

    if bus == "bluetooth":
        label = props.get("device.alias") or dev_desc or desc
        sub = "Bluetooth"
        codec = props.get("api.bluez5.codec")
        if codec:
            sub = f"Bluetooth · {codec.upper()}"
        return label, sub, "󰋋"

    label = nick or desc
    # Clean overly verbose Intel cAVS labels
    for prefix in ("Raptor Lake-P/U/H cAVS ", "Alder Lake-P ", "Tiger Lake-LP "):
        if label.startswith(prefix):
            label = label[len(prefix):]

    if "hdmi" in label.lower() or "displayport" in label.lower() or "video" in icon_name:
        return label, "HDMI / DisplayPort", "󰡁"
    if "headphone" in label.lower():
        return label, "Wired Audio", "󰋋"
    if "mic" in label.lower():
        return label, "Built-in Microphone", "󰍬"
    return label, "Built-in Audio", "󰓃"


def _is_port_available(item: dict, is_default: bool) -> bool:
    if is_default:
        return True
    ports = item.get("ports") or []
    if not ports:
        return True
    # Hide devices where every port is explicitly 'not available' (e.g. unplugged HDMI)
    return any(p.get("availability") != "not available" for p in ports)


def fetch_audio_state() -> tuple[list[AudioDevice], list[AudioDevice], list[AppStream]]:
    _, def_sink, _ = run_cmd(["pactl", "get-default-sink"])
    _, def_src, _ = run_cmd(["pactl", "get-default-source"])
    _, sinks_raw, _ = run_cmd(["pactl", "-f", "json", "list", "sinks"])
    _, srcs_raw, _ = run_cmd(["pactl", "-f", "json", "list", "sources"])
    _, apps_raw, _ = run_cmd(["pactl", "-f", "json", "list", "sink-inputs"])

    sinks: list[AudioDevice] = []
    try:
        for item in json.loads(sinks_raw or "[]"):
            name = item.get("name", "")
            is_def = name == def_sink
            if not _is_port_available(item, is_def):
                continue
            label, sub, icon = _friendly_device_label(item)
            sinks.append(
                AudioDevice(
                    name=name,
                    label=label,
                    subtitle=sub,
                    icon=icon,
                    volume=_parse_volume(item.get("volume", {})),
                    muted=bool(item.get("mute", False)),
                    is_default=is_def,
                )
            )
    except json.JSONDecodeError:
        pass
    sinks.sort(key=lambda d: (not d.is_default, d.label.lower()))

    sources: list[AudioDevice] = []
    try:
        for item in json.loads(srcs_raw or "[]"):
            name = item.get("name", "")
            if name.endswith(".monitor") or item.get("monitor_source"):
                continue
            is_def = name == def_src
            if not _is_port_available(item, is_def):
                continue
            label, sub, icon = _friendly_device_label(item)
            sources.append(
                AudioDevice(
                    name=name,
                    label=label,
                    subtitle=sub,
                    icon=icon if icon != "󰓃" else "󰍬",
                    volume=_parse_volume(item.get("volume", {})),
                    muted=bool(item.get("mute", False)),
                    is_default=is_def,
                )
            )
    except json.JSONDecodeError:
        pass
    sources.sort(key=lambda d: (not d.is_default, d.label.lower()))

    apps: list[AppStream] = []
    try:
        for item in json.loads(apps_raw or "[]"):
            props = item.get("properties", {}) or {}
            app_name = props.get("application.name") or props.get("node.name") or "Application"
            media = props.get("media.name") or ""
            if media == app_name:
                media = ""
            apps.append(
                AppStream(
                    index=int(item.get("index", 0)),
                    name=app_name,
                    media=media,
                    volume=_parse_volume(item.get("volume", {})),
                    muted=bool(item.get("mute", False)),
                )
            )
    except json.JSONDecodeError:
        pass

    return sinks, sources, apps


class AudioPopup(PopupApp):
    def __init__(self) -> None:
        super().__init__("org.hypr.popup.audio", width=380, height=480)
        self._tab = "output"
        self._sinks: list[AudioDevice] = []
        self._sources: list[AudioDevice] = []
        self._apps: list[AppStream] = []
        self._seg_buttons: dict[str, Gtk.Button] = {}

    def do_activate(self) -> None:
        if self.win is not None:
            self.win.present()
            return

        win = self.create_window("Audio")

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

        title = Gtk.Label(label="Sound", xalign=0)
        title.add_css_class("popup-title")
        title_box.append(title)

        self.subtitle = Gtk.Label(label="Loading…", xalign=0)
        self.subtitle.add_css_class("popup-subtitle")
        self.subtitle.set_ellipsize(Pango.EllipsizeMode.END)
        title_box.append(self.subtitle)

        ref_btn = Gtk.Button(label="󰑐")
        ref_btn.add_css_class("icon-btn")
        ref_btn.set_tooltip_text("Refresh audio devices")
        ref_btn.connect("clicked", lambda _b: self.refresh())
        header.append(ref_btn)

        # Segmented switcher
        seg_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        seg_bar.add_css_class("seg-bar")
        seg_bar.set_homogeneous(True)
        root.append(seg_bar)

        for key, label in (("output", "Output"), ("input", "Input"), ("apps", "Apps")):
            btn = Gtk.Button(label=label)
            btn.add_css_class("seg-btn")
            if key == self._tab:
                btn.add_css_class("active")
            btn.connect("clicked", lambda _b, k=key: self._select_tab(k))
            seg_bar.append(btn)
            self._seg_buttons[key] = btn

        # Scrollable content
        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root.append(scroller)

        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        scroller.set_child(self.content_box)

        win.present()
        self.refresh()

    def _select_tab(self, key: str) -> None:
        self._tab = key
        for k, btn in self._seg_buttons.items():
            btn.remove_css_class("active")
            if k == key:
                btn.add_css_class("active")
        self._render()

    def refresh(self) -> None:
        def _done(res: tuple[list[AudioDevice], list[AudioDevice], list[AppStream]]) -> None:
            self._sinks, self._sources, self._apps = res
            self._render()

        run_async(fetch_audio_state, _done)

    def _render(self) -> None:
        clear_box(self.content_box)

        active_sink = next((s for s in self._sinks if s.is_default), None)
        if active_sink:
            state_txt = "Muted" if active_sink.muted else f"{active_sink.volume}%"
            self.subtitle.set_label(f"{active_sink.label} · {state_txt}")
        else:
            self.subtitle.set_label("PipeWire Audio")

        if self._tab == "output":
            self._render_device_tab(self._sinks, is_input=False)
        elif self._tab == "input":
            self._render_device_tab(self._sources, is_input=True)
        else:
            self._render_apps_tab()

    def _render_device_tab(self, devices: list[AudioDevice], is_input: bool) -> None:
        active = next((d for d in devices if d.is_default), devices[0] if devices else None)

        if active is not None:
            self.content_box.append(self._build_master_slider(active, is_input=is_input))

        lbl = Gtk.Label(label="INPUT DEVICES" if is_input else "OUTPUT DEVICES", xalign=0)
        lbl.add_css_class("section-label")
        self.content_box.append(lbl)

        if not devices:
            empty = Gtk.Label(label="No devices available")
            empty.add_css_class("empty-state")
            self.content_box.append(empty)
            return

        for dev in devices:
            self.content_box.append(self._build_device_row(dev, is_input=is_input))

    def _build_master_slider(self, dev: AudioDevice, is_input: bool) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("card")

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        card.append(top)

        name = Gtk.Label(label=dev.label, xalign=0)
        name.add_css_class("item-title")
        name.set_hexpand(True)
        name.set_ellipsize(Pango.EllipsizeMode.END)
        top.append(name)

        pct_lbl = Gtk.Label(label="Muted" if dev.muted else f"{dev.volume}%")
        pct_lbl.add_css_class("item-sub")
        top.append(pct_lbl)

        slider_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        card.append(slider_row)

        if is_input:
            mute_glyph = "󰍭" if dev.muted else "󰍬"
        else:
            mute_glyph = "󰖁" if dev.muted else ("󰕿" if dev.volume < 35 else ("󰖀" if dev.volume < 70 else "󰕾"))

        mute_btn = Gtk.Button(label=mute_glyph)
        mute_btn.add_css_class("icon-btn")
        if dev.muted:
            mute_btn.add_css_class("active")
        mute_btn.connect("clicked", lambda _b: self._toggle_mute(dev, is_input=is_input))
        slider_row.append(mute_btn)

        max_vol = max(100, dev.volume)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, max_vol, 1)
        scale.set_draw_value(False)
        scale.set_hexpand(True)
        scale.set_value(dev.volume)

        def _on_val_changed(s: Gtk.Scale) -> None:
            v = int(round(s.get_value()))
            pct_lbl.set_label(f"{v}%")
            target_cmd = "set-source-volume" if is_input else "set-sink-volume"
            run_async(
                lambda: run_cmd(["pactl", target_cmd, dev.name, f"{v}%"]),
                lambda _r: None,
            )

        scale.connect("value-changed", _on_val_changed)
        slider_row.append(scale)

        return card

    def _build_device_row(self, dev: AudioDevice, is_input: bool) -> Gtk.Widget:
        btn = Gtk.Button()
        btn.add_css_class("row-button-active" if dev.is_default else "row-button")
        btn.connect("clicked", lambda _b, d=dev: self._set_default_device(d, is_input=is_input))

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn.set_child(row)

        icon = Gtk.Label(label=dev.icon)
        icon.add_css_class("nerd-icon")
        row.append(icon)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        info.set_hexpand(True)
        row.append(info)

        name = Gtk.Label(label=dev.label, xalign=0)
        name.add_css_class("item-title")
        name.set_ellipsize(Pango.EllipsizeMode.END)
        info.append(name)

        sub = Gtk.Label(label=dev.subtitle, xalign=0)
        sub.add_css_class("item-sub")
        info.append(sub)

        if dev.is_default:
            check = Gtk.Label(label="󰄬")
            check.add_css_class("nerd-icon")
            row.append(check)

        return btn

    def _render_apps_tab(self) -> None:
        if not self._apps:
            empty = Gtk.Label(label="No apps currently playing audio")
            empty.add_css_class("empty-state")
            self.content_box.append(empty)
            return

        lbl = Gtk.Label(label="ACTIVE STREAMS", xalign=0)
        lbl.add_css_class("section-label")
        self.content_box.append(lbl)

        for app in self._apps:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            card.add_css_class("card")

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            card.append(top)

            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            info.set_hexpand(True)
            top.append(info)

            name = Gtk.Label(label=app.name, xalign=0)
            name.add_css_class("item-title")
            name.set_ellipsize(Pango.EllipsizeMode.END)
            info.append(name)

            if app.media:
                sub = Gtk.Label(label=app.media, xalign=0)
                sub.add_css_class("item-sub")
                sub.set_ellipsize(Pango.EllipsizeMode.END)
                info.append(sub)

            pct_lbl = Gtk.Label(label="Muted" if app.muted else f"{app.volume}%")
            pct_lbl.add_css_class("item-sub")
            top.append(pct_lbl)

            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            card.append(row)

            mbtn = Gtk.Button(label="󰖁" if app.muted else "󰕾")
            mbtn.add_css_class("icon-btn")
            if app.muted:
                mbtn.add_css_class("active")
            mbtn.connect(
                "clicked",
                lambda _b, idx=app.index: run_async(
                    lambda: run_cmd(["pactl", "set-sink-input-mute", str(idx), "toggle"]),
                    lambda _r: self.refresh(),
                ),
            )
            row.append(mbtn)

            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, max(100, app.volume), 1)
            scale.set_draw_value(False)
            scale.set_hexpand(True)
            scale.set_value(app.volume)

            def _on_app_vol(s: Gtk.Scale, idx=app.index, lbl_ref=pct_lbl) -> None:
                v = int(round(s.get_value()))
                lbl_ref.set_label(f"{v}%")
                run_async(
                    lambda: run_cmd(["pactl", "set-sink-input-volume", str(idx), f"{v}%"]),
                    lambda _r: None,
                )

            scale.connect("value-changed", _on_app_vol)
            row.append(scale)

            self.content_box.append(card)

    def _toggle_mute(self, dev: AudioDevice, is_input: bool) -> None:
        cmd = "set-source-mute" if is_input else "set-sink-mute"
        run_async(
            lambda: run_cmd(["pactl", cmd, dev.name, "toggle"]),
            lambda _r: self.refresh(),
        )

    def _set_default_device(self, dev: AudioDevice, is_input: bool) -> None:
        def _work() -> None:
            if is_input:
                run_cmd(["pactl", "set-default-source", dev.name])
            else:
                run_cmd(["pactl", "set-default-sink", dev.name])
                # Move active streams to the newly selected output
                _, raw, _ = run_cmd(["pactl", "-f", "json", "list", "sink-inputs"])
                try:
                    for item in json.loads(raw or "[]"):
                        idx = item.get("index")
                        if idx is not None:
                            run_cmd(["pactl", "move-sink-input", str(idx), dev.name])
                except json.JSONDecodeError:
                    pass

        run_async(_work, lambda _r: self.refresh())


def main() -> int:
    app = AudioPopup()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
