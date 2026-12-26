#!/usr/bin/env python3
"""Minimal-dark GTK4 Wi-Fi popup manager backed by NetworkManager (nmcli)."""

from __future__ import annotations

import sys
from dataclasses import dataclass

from gi.repository import GLib, Gtk, Pango

from common import PopupApp, clear_box, run_async, run_cmd


@dataclass
class WifiNetwork:
    ssid: str
    signal: int
    security: str
    active: bool
    saved: bool
    band: str = ""


def signal_icon(strength: int) -> str:
    if strength >= 80:
        return "󰤨"
    if strength >= 60:
        return "󰤥"
    if strength >= 40:
        return "󰤢"
    if strength >= 20:
        return "󰤟"
    return "󰤯"


def _split_nmcli_line(line: str) -> list[str]:
    """Split nmcli terse ':'-separated fields respecting '\\:' escapes."""
    parts: list[str] = []
    buf: list[str] = []
    escaped = False
    for ch in line:
        if escaped:
            buf.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == ":":
            parts.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append("".join(buf))
    return parts


def fetch_wifi_state(rescan: bool = False) -> tuple[bool, list[WifiNetwork]]:
    _, radio, _ = run_cmd(["nmcli", "radio", "wifi"])
    enabled = radio.strip().lower() == "enabled"
    if not enabled:
        return False, []

    _, saved_out, _ = run_cmd(["nmcli", "-t", "-f", "NAME,TYPE", "connection", "show"])
    saved_ssids: set[str] = set()
    for line in saved_out.splitlines():
        cols = _split_nmcli_line(line)
        if len(cols) >= 2 and cols[1] == "802-11-wireless":
            saved_ssids.add(cols[0])

    cmd = ["nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL,SECURITY,FREQ", "dev", "wifi", "list"]
    if rescan:
        cmd += ["--rescan", "yes"]
    else:
        cmd += ["--rescan", "no"]

    _, out, _ = run_cmd(cmd, timeout=20.0)
    by_ssid: dict[str, WifiNetwork] = {}
    for line in out.splitlines():
        cols = _split_nmcli_line(line)
        if len(cols) < 4:
            continue
        active = cols[0].lower() == "yes"
        ssid = cols[1].strip()
        if not ssid:
            continue
        try:
            sig = int(cols[2])
        except ValueError:
            sig = 0
        sec = cols[3].strip()
        freq = cols[4].strip() if len(cols) > 4 else ""
        band = "5 GHz" if freq.startswith("5") else ("6 GHz" if freq.startswith("6") else "2.4 GHz" if freq else "")
        net = WifiNetwork(
            ssid=ssid,
            signal=sig,
            security=sec,
            active=active,
            saved=ssid in saved_ssids,
            band=band,
        )
        prev = by_ssid.get(ssid)
        if prev is None or (net.active and not prev.active) or (net.active == prev.active and net.signal > prev.signal):
            by_ssid[ssid] = net

    nets = sorted(by_ssid.values(), key=lambda n: (not n.active, not n.saved, -n.signal, n.ssid.lower()))
    return True, nets


class WifiPopup(PopupApp):
    def __init__(self) -> None:
        super().__init__("org.hypr.popup.wifi", width=360, height=470)
        self._busy = False
        self._updating_switch = False
        self._pending_ssid: str | None = None

    def do_activate(self) -> None:
        if self.win is not None:
            self.win.present()
            return

        win = self.create_window("Wi-Fi")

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

        title = Gtk.Label(label="Wi-Fi", xalign=0)
        title.add_css_class("popup-title")
        title_box.append(title)

        self.subtitle = Gtk.Label(label="Loading…", xalign=0)
        self.subtitle.add_css_class("popup-subtitle")
        self.subtitle.set_ellipsize(Pango.EllipsizeMode.END)
        title_box.append(self.subtitle)

        self.scan_btn = Gtk.Button(label="󰑐")
        self.scan_btn.add_css_class("icon-btn")
        self.scan_btn.set_tooltip_text("Scan for networks")
        self.scan_btn.connect("clicked", lambda _b: self.refresh(rescan=True))
        header.append(self.scan_btn)

        self.power_switch = Gtk.Switch()
        self.power_switch.set_valign(Gtk.Align.CENTER)
        self.power_switch.connect("state-set", self._on_power_toggled)
        header.append(self.power_switch)

        # Status banner
        self.status_lbl = Gtk.Label(label="", xalign=0)
        self.status_lbl.add_css_class("status-banner")
        self.status_lbl.set_wrap(True)
        self.status_lbl.set_visible(False)
        root.append(self.status_lbl)

        # Inline password box (hidden by default)
        self.pw_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.pw_card.add_css_class("card")
        self.pw_card.set_margin_bottom(8)
        self.pw_card.set_visible(False)
        root.append(self.pw_card)

        self.pw_title = Gtk.Label(label="", xalign=0)
        self.pw_title.add_css_class("item-title")
        self.pw_card.append(self.pw_title)

        self.pw_entry = Gtk.PasswordEntry()
        self.pw_entry.set_show_peek_icon(True)
        self.pw_entry.set_property("placeholder-text", "Enter Wi-Fi password")
        self.pw_entry.add_css_class("popup-entry")
        self.pw_entry.connect("activate", lambda _e: self._submit_password())
        self.pw_card.append(self.pw_entry)

        pw_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        pw_actions.set_halign(Gtk.Align.END)
        self.pw_card.append(pw_actions)

        cancel_btn = Gtk.Button(label="Cancel")
        cancel_btn.add_css_class("pill-btn")
        cancel_btn.connect("clicked", lambda _b: self._hide_password())
        pw_actions.append(cancel_btn)

        join_btn = Gtk.Button(label="Connect")
        join_btn.add_css_class("pill-btn")
        join_btn.add_css_class("primary")
        join_btn.connect("clicked", lambda _b: self._submit_password())
        pw_actions.append(join_btn)

        # Scrollable list
        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root.append(scroller)

        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        scroller.set_child(self.list_box)

        win.present()
        self.refresh(rescan=False)
        # Kick off a background rescan right after fast initial render
        GLib.timeout_add(300, self._initial_bg_scan)

    def _initial_bg_scan(self) -> bool:
        if not self._busy and self._pending_ssid is None:
            self.refresh(rescan=True, silent=True)
        return False

    def _set_status(self, text: str, error: bool = False) -> None:
        if not text:
            self.status_lbl.set_visible(False)
            return
        self.status_lbl.set_label(text)
        self.status_lbl.remove_css_class("error")
        if error:
            self.status_lbl.add_css_class("error")
        self.status_lbl.set_visible(True)

    def _show_password(self, ssid: str) -> None:
        self._pending_ssid = ssid
        self.dismiss_on_blur = False
        self.pw_title.set_label(f"Join \"{ssid}\"")
        self.pw_entry.set_text("")
        self.pw_card.set_visible(True)
        self.pw_entry.grab_focus()

    def _hide_password(self) -> None:
        self._pending_ssid = None
        self.dismiss_on_blur = True
        self.pw_card.set_visible(False)

    def _submit_password(self) -> None:
        if not self._pending_ssid:
            return
        ssid = self._pending_ssid
        password = self.pw_entry.get_text()
        if not password:
            return
        self._hide_password()
        self._connect_network(ssid, password=password)

    def _on_power_toggled(self, _sw: Gtk.Switch, state: bool) -> bool:
        if self._updating_switch:
            return False
        self._set_status("Turning Wi-Fi on…" if state else "Turning Wi-Fi off…")
        run_async(
            lambda: run_cmd(["nmcli", "radio", "wifi", "on" if state else "off"]),
            lambda _res: self.refresh(rescan=state),
        )
        return False

    def refresh(self, rescan: bool = False, silent: bool = False) -> None:
        if self._busy:
            return
        self._busy = True
        if rescan and not silent:
            self._set_status("Scanning nearby networks…")
            self.scan_btn.add_css_class("active")

        def _done(result: tuple[bool, list[WifiNetwork]]) -> None:
            self._busy = False
            self.scan_btn.remove_css_class("active")
            if rescan and not silent:
                self._set_status("")
            enabled, nets = result
            self._render(enabled, nets)

        run_async(lambda: fetch_wifi_state(rescan=rescan), _done)

    def _render(self, enabled: bool, nets: list[WifiNetwork]) -> None:
        self._updating_switch = True
        self.power_switch.set_active(enabled)
        self.power_switch.set_state(enabled)
        self._updating_switch = False

        clear_box(self.list_box)

        if not enabled:
            self.subtitle.set_label("Off")
            empty = Gtk.Label(label="Wi-Fi is turned off")
            empty.add_css_class("empty-state")
            self.list_box.append(empty)
            return

        active_nets = [n for n in nets if n.active]
        other_nets = [n for n in nets if not n.active]

        if active_nets:
            cur = active_nets[0]
            self.subtitle.set_label(f"Connected to {cur.ssid}")
            self._add_section_label("CONNECTED")
            self.list_box.append(self._build_connected_card(cur))
        else:
            self.subtitle.set_label("Not connected")

        self._add_section_label("NETWORKS")
        if not other_nets:
            empty = Gtk.Label(label="No other networks found")
            empty.add_css_class("empty-state")
            self.list_box.append(empty)
            return

        for net in other_nets:
            self.list_box.append(self._build_network_row(net))

    def _add_section_label(self, text: str) -> None:
        lbl = Gtk.Label(label=text, xalign=0)
        lbl.add_css_class("section-label")
        self.list_box.append(lbl)

    def _build_connected_card(self, net: WifiNetwork) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("card-active")

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        card.append(top)

        icon = Gtk.Label(label=signal_icon(net.signal))
        icon.add_css_class("nerd-icon")
        icon.set_valign(Gtk.Align.CENTER)
        top.append(icon)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        info.set_hexpand(True)
        top.append(info)

        name = Gtk.Label(label=net.ssid, xalign=0)
        name.add_css_class("item-title")
        name.set_ellipsize(Pango.EllipsizeMode.END)
        info.append(name)

        meta_parts = [f"{net.signal}%"]
        if net.band:
            meta_parts.append(net.band)
        if net.security and net.security != "--":
            meta_parts.append(net.security)
        sub = Gtk.Label(label=" · ".join(meta_parts), xalign=0)
        sub.add_css_class("item-sub")
        sub.set_ellipsize(Pango.EllipsizeMode.END)
        info.append(sub)

        badge = Gtk.Label(label="Connected")
        badge.add_css_class("badge-connected")
        badge.set_valign(Gtk.Align.CENTER)
        top.append(badge)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        actions.set_halign(Gtk.Align.END)
        card.append(actions)

        forget_btn = Gtk.Button(label="Forget")
        forget_btn.add_css_class("pill-btn")
        forget_btn.add_css_class("danger")
        forget_btn.connect("clicked", lambda _b, s=net.ssid: self._forget_network(s))
        actions.append(forget_btn)

        disc_btn = Gtk.Button(label="Disconnect")
        disc_btn.add_css_class("pill-btn")
        disc_btn.connect("clicked", lambda _b, s=net.ssid: self._disconnect_network(s))
        actions.append(disc_btn)

        return card

    def _build_network_row(self, net: WifiNetwork) -> Gtk.Widget:
        btn = Gtk.Button()
        btn.add_css_class("row-button")
        btn.connect("clicked", lambda _b, n=net: self._on_network_clicked(n))

        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn.set_child(row)

        icon = Gtk.Label(label=signal_icon(net.signal))
        icon.add_css_class("nerd-icon")
        row.append(icon)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        info.set_hexpand(True)
        row.append(info)

        name = Gtk.Label(label=net.ssid, xalign=0)
        name.add_css_class("item-title")
        name.set_ellipsize(Pango.EllipsizeMode.END)
        info.append(name)

        meta = [f"{net.signal}%"]
        if net.band:
            meta.append(net.band)
        sub = Gtk.Label(label=" · ".join(meta), xalign=0)
        sub.add_css_class("item-sub")
        info.append(sub)

        if net.saved:
            saved_badge = Gtk.Label(label="Saved")
            saved_badge.add_css_class("badge")
            saved_badge.set_valign(Gtk.Align.CENTER)
            row.append(saved_badge)

        if net.security and net.security != "--":
            lock = Gtk.Label(label="󰌾")
            lock.add_css_class("nerd-icon")
            lock.add_css_class("item-sub")
            row.append(lock)

        return btn

    def _on_network_clicked(self, net: WifiNetwork) -> None:
        secured = bool(net.security and net.security != "--")
        if net.saved or not secured:
            self._connect_network(net.ssid)
        else:
            self._show_password(net.ssid)

    def _connect_network(self, ssid: str, password: str | None = None) -> None:
        self._set_status(f"Connecting to {ssid}…")

        def _work() -> tuple[int, str, str]:
            if password is not None:
                return run_cmd(["nmcli", "dev", "wifi", "connect", ssid, "password", password], timeout=25.0)
            rc, out, err = run_cmd(["nmcli", "connection", "up", ssid], timeout=25.0)
            if rc != 0:
                return run_cmd(["nmcli", "dev", "wifi", "connect", ssid], timeout=25.0)
            return rc, out, err

        def _done(res: tuple[int, str, str]) -> None:
            rc, _out, err = res
            if rc != 0:
                self._set_status(f"Could not connect to {ssid}: {err or 'check password'}", error=True)
            else:
                self._set_status("")
            self.refresh(rescan=False)

        run_async(_work, _done)

    def _disconnect_network(self, ssid: str) -> None:
        self._set_status(f"Disconnecting from {ssid}…")
        run_async(
            lambda: run_cmd(["nmcli", "connection", "down", ssid]),
            lambda _r: (self._set_status(""), self.refresh(rescan=False)),
        )

    def _forget_network(self, ssid: str) -> None:
        self._set_status(f"Forgetting {ssid}…")
        run_async(
            lambda: run_cmd(["nmcli", "connection", "delete", ssid]),
            lambda _r: (self._set_status(""), self.refresh(rescan=False)),
        )


def main() -> int:
    app = WifiPopup()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
