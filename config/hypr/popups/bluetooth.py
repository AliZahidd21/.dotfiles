#!/usr/bin/env python3
"""Minimal-dark GTK4 Bluetooth popup manager backed by BlueZ (bluetoothctl)."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass

from gi.repository import GLib, Gtk, Pango

from common import PopupApp, clear_box, run_async, run_cmd


@dataclass
class BtDevice:
    mac: str
    name: str
    icon: str
    connected: bool
    paired: bool
    trusted: bool
    battery: int | None = None


def device_glyph(icon_name: str) -> str:
    icon = icon_name.lower()
    if any(k in icon for k in ("headset", "headphone", "earbud")):
        return "󰋋"
    if "audio" in icon or "speaker" in icon:
        return "󰓃"
    if "phone" in icon:
        return "󰏲"
    if "keyboard" in icon:
        return "󰌌"
    if "mouse" in icon:
        return "󰍽"
    if "gaming" in icon or "joypad" in icon:
        return "󰊴"
    if "computer" in icon:
        return "󰌢"
    return "󰂯"


def fetch_bt_state() -> tuple[bool, list[BtDevice]]:
    _, show_out, _ = run_cmd(["bluetoothctl", "show"])
    powered = "Powered: yes" in show_out
    if not powered:
        return False, []

    _, dev_out, _ = run_cmd(["bluetoothctl", "devices"])
    devices: list[BtDevice] = []
    for line in dev_out.splitlines():
        m = re.match(r"^Device\s+([0-9A-Fa-f:]{17})\s+(.*)$", line.strip())
        if not m:
            continue
        mac, fallback_name = m.group(1), m.group(2).strip()
        _, info_out, _ = run_cmd(["bluetoothctl", "info", mac], timeout=4.0)

        alias = fallback_name
        icon = ""
        connected = False
        paired = False
        trusted = False
        battery: int | None = None

        for iline in info_out.splitlines():
            s = iline.strip()
            if s.startswith("Alias:"):
                alias = s.split(":", 1)[1].strip() or alias
            elif s.startswith("Icon:"):
                icon = s.split(":", 1)[1].strip()
            elif s == "Connected: yes":
                connected = True
            elif s == "Paired: yes":
                paired = True
            elif s == "Trusted: yes":
                trusted = True
            elif s.startswith("Battery Percentage:"):
                bm = re.search(r"\((\d+)\)", s)
                if bm:
                    battery = int(bm.group(1))

        # Skip unnamed BLE noise (MAC-only devices) unless paired/connected
        if not paired and not connected and re.fullmatch(r"[0-9A-Fa-f:-]{17}", alias):
            continue

        devices.append(
            BtDevice(
                mac=mac,
                name=alias,
                icon=icon,
                connected=connected,
                paired=paired,
                trusted=trusted,
                battery=battery,
            )
        )

    devices.sort(key=lambda d: (not d.connected, not d.paired, d.name.lower()))
    return True, devices


class BluetoothPopup(PopupApp):
    def __init__(self) -> None:
        super().__init__("org.hypr.popup.bluetooth", width=360, height=470)
        self._busy = False
        self._updating_switch = False
        self._scan_proc: subprocess.Popen | None = None
        self._scan_timer_id: int | None = None

    def do_activate(self) -> None:
        if self.win is not None:
            self.win.present()
            return

        win = self.create_window("Bluetooth")
        win.connect("close-request", self._on_close)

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

        title = Gtk.Label(label="Bluetooth", xalign=0)
        title.add_css_class("popup-title")
        title_box.append(title)

        self.subtitle = Gtk.Label(label="Loading…", xalign=0)
        self.subtitle.add_css_class("popup-subtitle")
        title_box.append(self.subtitle)

        self.scan_btn = Gtk.Button(label="󰑐")
        self.scan_btn.add_css_class("icon-btn")
        self.scan_btn.set_tooltip_text("Scan for nearby devices")
        self.scan_btn.connect("clicked", lambda _b: self._toggle_scan())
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

        # Scrollable list
        scroller = Gtk.ScrolledWindow()
        scroller.set_vexpand(True)
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        root.append(scroller)

        self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
        scroller.set_child(self.list_box)

        win.present()
        self.refresh()

    def _on_close(self, _win) -> bool:
        self._stop_scan()
        return False

    def do_shutdown(self) -> None:
        self._stop_scan()
        super().do_shutdown()

    def _set_status(self, text: str, error: bool = False) -> None:
        if not text:
            self.status_lbl.set_visible(False)
            return
        self.status_lbl.set_label(text)
        self.status_lbl.remove_css_class("error")
        if error:
            self.status_lbl.add_css_class("error")
        self.status_lbl.set_visible(True)

    def _set_power(self, state: bool) -> tuple[int, str, str]:
        if state:
            rfkill = shutil.which("rfkill") or "/usr/sbin/rfkill"
            rc_rf, _, _ = run_cmd([rfkill, "unblock", "bluetooth"])
            if rc_rf == 0:
                time.sleep(0.3)
            res = run_cmd(["bluetoothctl", "power", "on"])
            if res[0] != 0:
                time.sleep(0.5)
                res = run_cmd(["bluetoothctl", "power", "on"])
            return res
        return run_cmd(["bluetoothctl", "power", "off"])

    def _on_power_toggled(self, _sw: Gtk.Switch, state: bool) -> bool:
        if self._updating_switch:
            return False
        if not state:
            self._stop_scan()
        self._set_status("Turning Bluetooth on…" if state else "Turning Bluetooth off…")

        def _done(res: tuple[int, str, str]) -> None:
            rc, out, err = res
            if rc != 0:
                msg = (err or out or "Failed to toggle Bluetooth").strip().splitlines()[-1]
                self._set_status(msg, error=True)
            else:
                self._set_status("")
            self.refresh()

        run_async(lambda: self._set_power(state), _done)
        return False

    def _toggle_scan(self) -> None:
        if self._scan_proc is not None and self._scan_proc.poll() is None:
            self._stop_scan()
            self._set_status("")
            self.refresh()
            return

        self.scan_btn.add_css_class("active")
        self._set_status("Scanning for nearby devices (12s)…")
        try:
            self._scan_proc = subprocess.Popen(
                ["bluetoothctl", "--timeout", "12", "scan", "on"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            self.scan_btn.remove_css_class("active")
            self._set_status("Failed to start Bluetooth scan", error=True)
            return

        self._scan_timer_id = GLib.timeout_add(2200, self._poll_scan)

    def _poll_scan(self) -> bool:
        self.refresh()
        if self._scan_proc is None or self._scan_proc.poll() is not None:
            self._stop_scan()
            self._set_status("")
            return False
        return True

    def _stop_scan(self) -> None:
        if self._scan_timer_id is not None:
            GLib.source_remove(self._scan_timer_id)
            self._scan_timer_id = None
        if self._scan_proc is not None:
            if self._scan_proc.poll() is None:
                self._scan_proc.terminate()
            self._scan_proc = None
        if hasattr(self, "scan_btn"):
            self.scan_btn.remove_css_class("active")

    def refresh(self) -> None:
        if self._busy:
            return
        self._busy = True

        def _done(result: tuple[bool, list[BtDevice]]) -> None:
            self._busy = False
            powered, devs = result
            self._render(powered, devs)

        run_async(fetch_bt_state, _done)

    def _render(self, powered: bool, devs: list[BtDevice]) -> None:
        self._updating_switch = True
        self.power_switch.set_active(powered)
        self.power_switch.set_state(powered)
        self._updating_switch = False

        clear_box(self.list_box)

        if not powered:
            self.subtitle.set_label("Off")
            empty = Gtk.Label(label="Bluetooth is turned off")
            empty.add_css_class("empty-state")
            self.list_box.append(empty)
            return

        connected = [d for d in devs if d.connected]
        paired = [d for d in devs if d.paired and not d.connected]
        nearby = [d for d in devs if not d.paired and not d.connected]

        if connected:
            self.subtitle.set_label(
                connected[0].name if len(connected) == 1 else f"{len(connected)} devices connected"
            )
            self._add_section("CONNECTED")
            for dev in connected:
                self.list_box.append(self._build_device_card(dev))
        else:
            self.subtitle.set_label("On · Not connected")

        if paired:
            self._add_section("MY DEVICES")
            for dev in paired:
                self.list_box.append(self._build_device_card(dev))

        if nearby:
            self._add_section("NEARBY")
            for dev in nearby:
                self.list_box.append(self._build_device_card(dev))

        if not devs:
            empty = Gtk.Label(label="No devices found — click 󰑐 to scan")
            empty.add_css_class("empty-state")
            self.list_box.append(empty)

    def _add_section(self, text: str) -> None:
        lbl = Gtk.Label(label=text, xalign=0)
        lbl.add_css_class("section-label")
        self.list_box.append(lbl)

    def _build_device_card(self, dev: BtDevice) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        card.add_css_class("card-active" if dev.connected else "card")

        icon = Gtk.Label(label=device_glyph(dev.icon))
        icon.add_css_class("nerd-icon")
        icon.set_valign(Gtk.Align.CENTER)
        card.append(icon)

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info.set_hexpand(True)
        info.set_valign(Gtk.Align.CENTER)
        card.append(info)

        name = Gtk.Label(label=dev.name, xalign=0)
        name.add_css_class("item-title")
        name.set_ellipsize(Pango.EllipsizeMode.END)
        info.append(name)

        meta_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        info.append(meta_box)

        if dev.connected:
            b = Gtk.Label(label="Connected")
            b.add_css_class("badge-connected")
            meta_box.append(b)
            if dev.battery is not None:
                bat = Gtk.Label(label=f"󰥉 {dev.battery}%")
                bat.add_css_class("badge")
                bat.add_css_class("nerd-icon")
                meta_box.append(bat)
        elif dev.paired:
            sub = Gtk.Label(label="Paired", xalign=0)
            sub.add_css_class("item-sub")
            meta_box.append(sub)
        else:
            sub = Gtk.Label(label=dev.mac, xalign=0)
            sub.add_css_class("item-sub")
            meta_box.append(sub)

        actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        actions.set_valign(Gtk.Align.CENTER)
        card.append(actions)

        if dev.connected:
            disc = Gtk.Button(label="Disconnect")
            disc.add_css_class("pill-btn")
            disc.connect("clicked", lambda _b, d=dev: self._disconnect(d))
            actions.append(disc)
        elif dev.paired:
            conn = Gtk.Button(label="Connect")
            conn.add_css_class("pill-btn")
            conn.add_css_class("primary")
            conn.connect("clicked", lambda _b, d=dev: self._connect(d))
            actions.append(conn)

            rem = Gtk.Button(label="󰆴")
            rem.add_css_class("pill-btn")
            rem.add_css_class("danger")
            rem.add_css_class("nerd-icon")
            rem.set_tooltip_text("Forget device")
            rem.connect("clicked", lambda _b, d=dev: self._remove(d))
            actions.append(rem)
        else:
            pair = Gtk.Button(label="Pair")
            pair.add_css_class("pill-btn")
            pair.add_css_class("primary")
            pair.connect("clicked", lambda _b, d=dev: self._pair_and_connect(d))
            actions.append(pair)

        return card

    def _connect(self, dev: BtDevice) -> None:
        self._set_status(f"Connecting to {dev.name}…")

        def _done(res: tuple[int, str, str]) -> None:
            rc, out, err = res
            if rc != 0 or "Failed" in out:
                self._set_status(f"Could not connect to {dev.name}", error=True)
            else:
                self._set_status("")
            self.refresh()

        run_async(lambda: run_cmd(["bluetoothctl", "connect", dev.mac], timeout=15.0), _done)

    def _disconnect(self, dev: BtDevice) -> None:
        self._set_status(f"Disconnecting {dev.name}…")
        run_async(
            lambda: run_cmd(["bluetoothctl", "disconnect", dev.mac], timeout=10.0),
            lambda _r: (self._set_status(""), self.refresh()),
        )

    def _remove(self, dev: BtDevice) -> None:
        self._set_status(f"Removing {dev.name}…")
        run_async(
            lambda: run_cmd(["bluetoothctl", "remove", dev.mac], timeout=10.0),
            lambda _r: (self._set_status(""), self.refresh()),
        )

    def _pair_and_connect(self, dev: BtDevice) -> None:
        self._set_status(f"Pairing with {dev.name}…")

        def _work() -> tuple[int, str, str]:
            run_cmd(["bluetoothctl", "pair", dev.mac], timeout=15.0)
            run_cmd(["bluetoothctl", "trust", dev.mac], timeout=5.0)
            return run_cmd(["bluetoothctl", "connect", dev.mac], timeout=15.0)

        def _done(res: tuple[int, str, str]) -> None:
            rc, out, _err = res
            if rc != 0 or "Failed" in out:
                self._set_status(f"Pairing with {dev.name} failed", error=True)
            else:
                self._set_status("")
            self.refresh()

        run_async(_work, _done)


def main() -> int:
    app = BluetoothPopup()
    return app.run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
