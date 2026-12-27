#!/usr/bin/env python3
"""Event-driven AC / Battery power-mode daemon for Hyprland (0.57+ Lua eval).

Automatically switches desktop power profile on AC/battery transitions:
- On AC (charging / plugged in):
    * Ember audio-reactive wallpaper
    * Full Hyprland animations, shadows, 3-pass dark-glass blur, color management
- On Battery (efficiency mode):
    * Stops Ember and restores the user's selected static/video wallpaper
    * Reduced Hyprland animations (no looping borderangle), blur & shadows off, cm_enabled off
    * Keeps native 60 Hz refresh rate and never touches display brightness
    * Automatically switches TLP to `power-saver` (SAV) when battery <= 20%

Listens to UPower and logind PrepareForSleep over System D-Bus (zero polling).
"""

from __future__ import annotations

import argparse
import fcntl
import json
import logging
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from gi.repository import Gio, GLib

HOME = Path.home()
EMBER_TOGGLE = HOME / "ember-wallpaper" / "ember-toggle.sh"
STATE_FILE = HOME / ".cache" / "ember-prev-wallpaper"
RUNTIME_DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp")
LOCK_FILE = RUNTIME_DIR / f"power-mode-daemon-{os.getuid()}.lock"
LOG_FILE = RUNTIME_DIR / "power-mode-daemon.log"

PANEL_NAME = "eDP-1"
BAT_OBJECT_PATH = "/org/freedesktop/UPower/devices/battery_BAT0"
LOW_BAT_THRESHOLD = 20

DEBOUNCE_MS = 400
RESUME_DELAY_MS = 1200


def setup_logging() -> logging.Logger:
    logger = logging.getLogger("power-mode-daemon")
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")

    try:
        fh = logging.FileHandler(LOG_FILE)
        fh.setFormatter(fmt)
        logger.addHandler(fh)
    except OSError:
        pass

    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)
    return logger


LOG = setup_logging()


def is_proc_running(name: str) -> bool:
    res = subprocess.run(
        ["pgrep", "-x", name],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return res.returncode == 0


def read_ac_online_sysfs() -> bool | None:
    ps_dir = Path("/sys/class/power_supply")
    if not ps_dir.is_dir():
        return None
    found_mains = False
    for entry in ps_dir.iterdir():
        try:
            ptype = (entry / "type").read_text().strip()
            if ptype == "Mains":
                found_mains = True
                if (entry / "online").read_text().strip() == "1":
                    return True
        except OSError:
            continue
    return False if found_mains else None


def read_on_battery(bus: Gio.DBusConnection | None = None) -> bool:
    """Return True when running on battery, False when on AC."""
    if bus is not None:
        try:
            res = bus.call_sync(
                "org.freedesktop.UPower",
                "/org/freedesktop/UPower",
                "org.freedesktop.DBus.Properties",
                "Get",
                GLib.Variant("(ss)", ("org.freedesktop.UPower", "OnBattery")),
                GLib.VariantType("(v)"),
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
            return bool(res.unpack()[0])
        except Exception as exc:
            LOG.warning("UPower D-Bus query failed (%s); falling back to sysfs", exc)

    ac = read_ac_online_sysfs()
    if ac is not None:
        return not ac
    return False


def read_battery_percentage(bus: Gio.DBusConnection | None = None) -> float | None:
    if bus is not None:
        try:
            res = bus.call_sync(
                "org.freedesktop.UPower",
                BAT_OBJECT_PATH,
                "org.freedesktop.DBus.Properties",
                "Get",
                GLib.Variant("(ss)", ("org.freedesktop.UPower.Device", "Percentage")),
                GLib.VariantType("(v)"),
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
            return float(res.unpack()[0])
        except Exception:
            pass

    cap = Path("/sys/class/power_supply/BAT0/capacity")
    if cap.is_file():
        try:
            return float(cap.read_text().strip())
        except OSError:
            pass
    return None


def get_tlp_profile() -> str | None:
    if not shutil.which("tlpctl"):
        return None
    try:
        res = subprocess.run(["tlpctl", "get"], capture_output=True, text=True, timeout=5)
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return None


def set_tlp_profile(profile: str) -> bool:
    if not shutil.which("tlpctl"):
        return False
    try:
        res = subprocess.run(["tlpctl", profile], capture_output=True, text=True, timeout=5)
        if res.returncode == 0:
            LOG.info("Switched TLP profile to %s", profile)
            return True
        LOG.warning("tlpctl %s failed (rc=%d): %s %s", profile, res.returncode, res.stdout, res.stderr)
    except Exception as exc:
        LOG.warning("Failed running tlpctl %s: %s", profile, exc)
    return False


def notify(title: str, body: str) -> None:
    if not shutil.which("notify-send"):
        return
    try:
        subprocess.run(
            ["notify-send", "-u", "low", "-a", "Power Mode", title, body],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
    except Exception:
        pass


def get_panel_refresh(panel_name: str = PANEL_NAME) -> float | None:
    try:
        res = subprocess.run(
            ["hyprctl", "monitors", "-j"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode != 0:
            return None
        for mon in json.loads(res.stdout):
            if mon.get("name") == panel_name:
                return float(mon.get("refreshRate", 0.0))
    except Exception:
        return None
    return None


def apply_hyprland_profile(on_battery: bool) -> None:
    """Apply Hyprland animations and compositor effects (leaves refresh rate & brightness untouched)."""
    if on_battery:
        lua_code = (
            'hl.animation({ leaf = "borderangle", enabled = false }); '
            'hl.animation({ leaf = "windows", enabled = true, speed = 2, bezier = "default", style = "slide" }); '
            'hl.animation({ leaf = "windowsIn", enabled = true, speed = 2, bezier = "default", style = "slide" }); '
            'hl.animation({ leaf = "windowsOut", enabled = true, speed = 2, bezier = "default", style = "slide" }); '
            'hl.animation({ leaf = "windowsMove", enabled = true, speed = 2, bezier = "default", style = "slide" }); '
            'hl.animation({ leaf = "fade", enabled = true, speed = 2, bezier = "default" }); '
            'hl.animation({ leaf = "workspaces", enabled = true, speed = 2, bezier = "default", style = "slide" }); '
            'hl.animation({ leaf = "workspacesIn", enabled = true, speed = 2, bezier = "default", style = "slide" }); '
            'hl.animation({ leaf = "workspacesOut", enabled = true, speed = 2, bezier = "default", style = "slide" }); '
            'hl.config({ '
            'decoration = { shadow = { enabled = false }, blur = { enabled = false }, inactive_opacity = 1.0 }, '
            'render = { direct_scanout = 1, cm_enabled = false } '
            '})'
        )
    else:
        lua_code = (
            'hl.animation({ leaf = "borderangle", enabled = true, speed = 100, bezier = "liner", style = "loop" }); '
            'hl.animation({ leaf = "windows", enabled = true, speed = 6, bezier = "wind", style = "slide" }); '
            'hl.animation({ leaf = "windowsIn", enabled = true, speed = 5, bezier = "winIn", style = "slide" }); '
            'hl.animation({ leaf = "windowsOut", enabled = true, speed = 3, bezier = "smoothOut", style = "slide" }); '
            'hl.animation({ leaf = "windowsMove", enabled = true, speed = 5, bezier = "wind", style = "slide" }); '
            'hl.animation({ leaf = "fade", enabled = true, speed = 3, bezier = "smoothOut" }); '
            'hl.animation({ leaf = "workspaces", enabled = true, speed = 5, bezier = "overshot" }); '
            'hl.animation({ leaf = "workspacesIn", enabled = true, speed = 5, bezier = "winIn", style = "slide" }); '
            'hl.animation({ leaf = "workspacesOut", enabled = true, speed = 5, bezier = "winOut", style = "slide" }); '
            'hl.config({ '
            'decoration = { shadow = { enabled = true }, blur = { enabled = true, passes = 3, special = true, popups = true }, inactive_opacity = 0.96 }, '
            'render = { direct_scanout = 1, cm_enabled = true } '
            '})'
        )

    try:
        res = subprocess.run(
            ["hyprctl", "eval", lua_code],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0:
            LOG.info("Applied Hyprland %s profile", "battery" if on_battery else "AC")
        else:
            LOG.error("hyprctl eval failed (rc=%d): %s %s", res.returncode, res.stdout, res.stderr)
    except Exception as exc:
        LOG.error("Failed applying Hyprland profile: %s", exc)


def run_ember_toggle(action: str) -> bool:
    if not EMBER_TOGGLE.is_file():
        LOG.error("Missing ember toggle script: %s", EMBER_TOGGLE)
        return False
    try:
        res = subprocess.run(
            [str(EMBER_TOGGLE), action],
            capture_output=True,
            text=True,
            timeout=15,
        )
        out = (res.stdout or "").strip()
        err = (res.stderr or "").strip()
        if res.returncode == 0:
            if out:
                LOG.info("%s", out)
            return True
        LOG.error("ember-toggle.sh %s failed (rc=%d): %s %s", action, res.returncode, out, err)
        return False
    except Exception as exc:
        LOG.error("Failed running ember-toggle.sh %s: %s", action, exc)
        return False


def apply_ac_mode() -> None:
    """Performance / charging mode: Ember wallpaper + full Hyprland effects."""
    apply_hyprland_profile(on_battery=False)
    if is_proc_running("ember-wallpaper"):
        LOG.info("AC mode: ember-wallpaper already running")
        return
    LOG.info("Switching to AC mode -> starting ember-wallpaper")
    run_ember_toggle("start")


def apply_battery_mode() -> None:
    """Efficiency / battery mode: normal wallpaper + reduced Hyprland effects."""
    apply_hyprland_profile(on_battery=True)
    ember_up = is_proc_running("ember-wallpaper")
    static_up = is_proc_running("swww-daemon") or is_proc_running("mpvpaper")

    if ember_up:
        LOG.info("Switching to Battery mode -> restoring normal wallpaper")
        run_ember_toggle("stop")
    elif not static_up:
        LOG.info("Battery mode: no wallpaper daemon running -> restoring normal wallpaper")
        run_ember_toggle("stop")
    else:
        LOG.info("Battery mode: normal wallpaper already active")


def apply_mode(on_battery: bool) -> None:
    if on_battery:
        apply_battery_mode()
    else:
        apply_ac_mode()


class PowerModeDaemon:
    def __init__(self) -> None:
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self.loop = GLib.MainLoop()
        self.last_on_battery: bool | None = None
        self.low_bat_sav_active: bool = False
        self.pending_timer_id: int | None = None

    def _check_low_battery_sav(self, on_battery: bool, pct: float | None = None) -> None:
        if not on_battery:
            self.low_bat_sav_active = False
            return

        if pct is None:
            pct = read_battery_percentage(self.bus)
        if pct is None:
            return

        if pct <= LOW_BAT_THRESHOLD and not self.low_bat_sav_active:
            LOG.info("Battery at %.0f%% (<= %d%%) -> enabling TLP power-saver", pct, LOW_BAT_THRESHOLD)
            if set_tlp_profile("power-saver"):
                self.low_bat_sav_active = True
                notify(
                    "Power-Saver Enabled",
                    f"Battery at {pct:.0f}% — switched TLP to power-saver profile.",
                )
        elif pct > LOW_BAT_THRESHOLD + 5:
            self.low_bat_sav_active = False

    def _schedule_sync(self, delay_ms: int, force: bool = False) -> None:
        if self.pending_timer_id is not None:
            GLib.source_remove(self.pending_timer_id)
            self.pending_timer_id = None

        def _do_sync() -> bool:
            self.pending_timer_id = None
            on_battery = read_on_battery(self.bus)
            if force or on_battery != self.last_on_battery:
                LOG.info(
                    "Power state %s -> %s",
                    "init" if self.last_on_battery is None else ("battery" if self.last_on_battery else "AC"),
                    "battery" if on_battery else "AC",
                )
                self.last_on_battery = on_battery
                apply_mode(on_battery)
            self._check_low_battery_sav(on_battery)
            return GLib.SOURCE_REMOVE

        self.pending_timer_id = GLib.timeout_add(delay_ms, _do_sync)

    def _on_upower_props_changed(
        self,
        _connection,
        _sender_name,
        _object_path,
        _interface_name,
        _signal_name,
        parameters,
    ) -> None:
        iface, changed, _invalidated = parameters.unpack()
        if iface == "org.freedesktop.UPower" and "OnBattery" in changed:
            self._schedule_sync(DEBOUNCE_MS, force=False)

    def _on_battery_props_changed(
        self,
        _connection,
        _sender_name,
        _object_path,
        _interface_name,
        _signal_name,
        parameters,
    ) -> None:
        iface, changed, _invalidated = parameters.unpack()
        if iface == "org.freedesktop.UPower.Device" and "Percentage" in changed:
            pct = float(changed["Percentage"])
            on_battery = read_on_battery(self.bus)
            self._check_low_battery_sav(on_battery, pct=pct)

    def _on_prepare_for_sleep(
        self,
        _connection,
        _sender_name,
        _object_path,
        _interface_name,
        _signal_name,
        parameters,
    ) -> None:
        (going_to_sleep,) = parameters.unpack()
        if not going_to_sleep:
            LOG.info("Resumed from sleep; re-checking power state")
            self._schedule_sync(RESUME_DELAY_MS, force=False)

    def run(self) -> None:
        self.bus.signal_subscribe(
            "org.freedesktop.UPower",
            "org.freedesktop.DBus.Properties",
            "PropertiesChanged",
            "/org/freedesktop/UPower",
            None,
            Gio.DBusSignalFlags.NONE,
            self._on_upower_props_changed,
        )
        self.bus.signal_subscribe(
            "org.freedesktop.UPower",
            "org.freedesktop.DBus.Properties",
            "PropertiesChanged",
            BAT_OBJECT_PATH,
            None,
            Gio.DBusSignalFlags.NONE,
            self._on_battery_props_changed,
        )
        self.bus.signal_subscribe(
            "org.freedesktop.login1",
            "org.freedesktop.login1.Manager",
            "PrepareForSleep",
            "/org/freedesktop/login1",
            None,
            Gio.DBusSignalFlags.NONE,
            self._on_prepare_for_sleep,
        )

        # Give Hyprland startup wallpaper daemon a brief head start if just launched
        if not (is_proc_running("swww-daemon") or is_proc_running("mpvpaper") or is_proc_running("ember-wallpaper")):
            time.sleep(0.6)

        initial = read_on_battery(self.bus)
        self.last_on_battery = initial
        LOG.info("Daemon started (initial state: %s)", "battery" if initial else "AC")
        apply_mode(initial)
        self._check_low_battery_sav(initial)

        def _handle_signal(*_args) -> None:
            LOG.info("Shutting down power-mode-daemon")
            self.loop.quit()

        signal.signal(signal.SIGTERM, _handle_signal)
        signal.signal(signal.SIGINT, _handle_signal)
        self.loop.run()


def acquire_lock():
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    fp = open(LOCK_FILE, "w")
    try:
        fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fp.close()
        return None
    fp.write(f"{os.getpid()}\n")
    fp.flush()
    return fp


def print_status() -> None:
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    except Exception:
        bus = None
    on_bat = read_on_battery(bus)
    pct = read_battery_percentage(bus)
    tlp_prof = get_tlp_profile()

    running_bg = [
        p for p in ("ember-wallpaper", "swww-daemon", "mpvpaper") if is_proc_running(p)
    ]
    saved = STATE_FILE.read_text().strip() if STATE_FILE.is_file() else "(none)"
    hz = get_panel_refresh(PANEL_NAME)

    daemon_running = False
    if LOCK_FILE.is_file():
        try:
            with open(LOCK_FILE, "r+") as fp:
                fcntl.flock(fp.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(fp.fileno(), fcntl.LOCK_UN)
        except BlockingIOError:
            daemon_running = True
        except OSError:
            pass

    print(f"Power source   : {'Battery' if on_bat else 'AC (charging/plugged)'}" + (f" ({pct:.0f}%)" if pct is not None else ""))
    print(f"TLP profile    : {tlp_prof or 'unknown'} (auto power-saver <= {LOW_BAT_THRESHOLD}%)")
    print(f"Active bg      : {', '.join(running_bg) if running_bg else 'none'}")
    print(f"Saved battery  : {saved}")
    print(f"Panel refresh  : {f'{hz:.2f} Hz' if hz is not None else 'unknown'} ({PANEL_NAME})")
    print(f"Daemon running : {'yes' if daemon_running else 'no'}")
    print(f"Log file       : {LOG_FILE}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Hyprland AC/Battery power-mode daemon")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--daemon", action="store_true", help="Run continuously in background (default)")
    group.add_argument("--apply", action="store_true", help="Sync power mode once for current power state and exit")
    group.add_argument("--status", action="store_true", help="Show current power, display, & wallpaper state")
    args = parser.parse_args()

    if args.status:
        print_status()
        return 0

    if args.apply:
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        apply_mode(read_on_battery(bus))
        return 0

    lock_fp = acquire_lock()
    if lock_fp is None:
        LOG.info("Another power-mode-daemon instance is already running; exiting")
        return 0

    try:
        PowerModeDaemon().run()
    finally:
        lock_fp.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
