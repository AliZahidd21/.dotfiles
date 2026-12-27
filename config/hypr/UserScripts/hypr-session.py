#!/usr/bin/env python3
"""
hypr-session.py — Automatic dynamic session save & restore for Hyprland.

Saves the exact apps open in your Hyprland session (and their workspaces)
and restores only those apps on your next login.

Subcommands:
  daemon              Restore saved session (once), then track window changes live.
  save [--freeze]     Snapshot currently open apps immediately (--freeze locks saving for 60s).
  restore [--dry-run] Restore apps from the saved session file.
  status              Show daemon status and currently saved session.
"""

from __future__ import annotations

import argparse
import configparser
import fcntl
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

STATE_DIR = Path.home() / ".local" / "state" / "hypr-session"
SESSION_FILE = STATE_DIR / "session.json"
FREEZE_FILE = STATE_DIR / "freeze_until"
PID_FILE = STATE_DIR / "daemon.pid"
LOG_FILE = STATE_DIR / "daemon.log"
DROPTERM_ADDR_FILE = Path("/tmp/dropdown_terminal_addr")

DEBOUNCE_SECONDS = 2.5
STARTUP_DELAY_SECONDS = 2.5
LAUNCH_STAGGER_SECONDS = 0.4
RESTORE_GRACE_SECONDS = 8.0
FREEZE_DURATION_SECONDS = 60.0
MAX_LOG_BYTES = 256 * 1024

DESKTOP_DIRS = [
    Path.home() / ".local" / "share" / "applications",
    Path("/usr/local/share/applications"),
    Path("/usr/share/applications"),
    Path("/var/lib/flatpak/exports/share/applications"),
    Path.home() / ".local" / "share" / "flatpak" / "exports" / "share" / "applications",
    Path("/var/lib/snapd/desktop/applications"),
    Path("/usr/share/spotify"),
]

# Transient, overlay, popup, and system-helper window classes to never save.
IGNORED_CLASSES = {
    "",
    "kitty-dropterm",
    "rofi",
    "wlogout",
    "wofi",
    "fuzzel",
    "tofi",
    "swaync",
    "swaync-control-center",
    "swaync-notification-window",
    "swaync-client",
    "org.hypr.sharepicker",
    "xdg-desktop-portal-gtk",
    "xdg-desktop-portal-hyprland",
    "xdg-desktop-portal-kde",
    "org.kde.polkit-kde-authentication-agent-1",
    "polkit-gnome-authentication-agent-1",
    "gcr-prompter",
    "zenity",
    "yad",
    "nm-applet",
    "nm-connection-editor",
    "blueman-manager",
    "blueman-adapters",
    "pavucontrol",
    "org.pulseaudio.pavucontrol",
    "com.saivert.pwvucontrol",
    "nwg-displays",
    "nwg-look",
}

IGNORED_CLASS_PREFIXES = (
    "org.hypr.popup.",
)

IGNORED_TITLES = {
    "Picture-in-Picture",
    "Authentication Required",
    "Save As",
    "Open Files",
    "Add Folder to Workspace",
    "SDDM Background",
}

# Apps where multiple windows are independent instances and should each be restored.
MULTI_INSTANCE_CLASSES = {
    "kitty",
    "alacritty",
    "foot",
    "org.wezfurlong.wezterm",
    "com.mitchellh.ghostty",
    "thunar",
    "org.gnome.nautilus",
    "org.kde.dolphin",
    "pcmanfm-qt",
}

# Known class -> preferred command overrides (used only if binary exists).
KNOWN_CLASS_COMMANDS: dict[str, list[str]] = {
    "code": ["code"],
    "code-url-handler": ["code"],
    "com.microsoft.vscode": ["code"],
    "codium": ["codium"],
    "vscodium": ["codium"],
    "spotify": ["spotify"],
    "antigravity-app": ["/opt/Antigravity/antigravity-app"],
    "thunar": ["thunar"],
    "org.gnome.nautilus": ["nautilus", "--new-window"],
    "org.kde.dolphin": ["dolphin"],
    "kitty": ["kitty"],
    "firefox": ["firefox"],
    "firefox-esr": ["firefox-esr"],
    "org.mozilla.firefox": ["firefox"],
}

GENERIC_INTERPRETERS = {
    "python",
    "python3",
    "node",
    "nodejs",
    "electron",
    "bash",
    "sh",
    "zsh",
    "fish",
    "dash",
    "java",
    "ruby",
    "perl",
    "wine",
    "wine64",
    "wineserver",
}

XDG_FIELD_CODES = {
    "%f", "%F", "%u", "%U", "%d", "%D", "%n", "%N",
    "%i", "%c", "%k", "%v", "%m", "@@", "@@u", "@@f",
}

CHROME_PWA_RE = re.compile(r"^chrome-([a-z]{32})-(.+)$")
FLATPAK_CGROUP_RE = re.compile(r"app-flatpak-([A-Za-z0-9_.-]+)-\d+\.scope")
CHROME_USER_DATA_DIR = Path.home() / ".config" / "google-chrome"


def log(msg: str) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}\n"
    try:
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > MAX_LOG_BYTES:
            old = LOG_FILE.read_text(errors="replace")[-MAX_LOG_BYTES // 2 :]
            LOG_FILE.write_text(old)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line)
    except OSError:
        pass


def run_cmd(cmd: list[str], timeout: float = 5.0) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def hyprctl_json(subcmd: str) -> Any:
    res = run_cmd(["hyprctl", subcmd, "-j"], timeout=4.0)
    if not res or res.returncode != 0 or not res.stdout.strip():
        return None
    try:
        return json.loads(res.stdout)
    except json.JSONDecodeError:
        return None


def is_system_shutting_down() -> bool:
    """Detect shutdown/reboot via systemd state and systemd-logind."""
    res = run_cmd(["systemctl", "is-system-running"], timeout=2.0)
    if res and res.stdout.strip() == "stopping":
        return True
    res = run_cmd(
        [
            "busctl",
            "get-property",
            "org.freedesktop.login1",
            "/org/freedesktop/login1",
            "org.freedesktop.login1.Manager",
            "PreparingForShutdown",
        ],
        timeout=2.0,
    )
    if res and res.returncode == 0 and "true" in res.stdout.lower():
        return True
    return False


def is_frozen() -> bool:
    try:
        if not FREEZE_FILE.exists():
            return False
        until = float(FREEZE_FILE.read_text().strip())
        if time.time() < until:
            return True
        FREEZE_FILE.unlink(missing_ok=True)
    except (OSError, ValueError):
        pass
    return False


def write_freeze(seconds: float = FREEZE_DURATION_SECONDS) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    FREEZE_FILE.write_text(f"{time.time() + seconds:.3f}\n", encoding="utf-8")


def clear_freeze() -> None:
    try:
        FREEZE_FILE.unlink(missing_ok=True)
    except OSError:
        pass


def read_dropterm_addr() -> str:
    try:
        if DROPTERM_ADDR_FILE.exists():
            return DROPTERM_ADDR_FILE.read_text(encoding="utf-8").strip().lower()
    except OSError:
        pass
    return ""


def read_proc_comm(pid: int) -> str:
    try:
        return Path(f"/proc/{pid}/comm").read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def read_proc_cmdline(pid: int) -> list[str]:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
        return [arg.decode("utf-8", errors="replace") for arg in raw.split(b"\x00") if arg]
    except OSError:
        return []


def read_proc_environ(pid: int) -> dict[str, str]:
    env: dict[str, str] = {}
    try:
        raw = Path(f"/proc/{pid}/environ").read_bytes()
        for entry in raw.split(b"\x00"):
            if b"=" in entry:
                k, v = entry.split(b"=", 1)
                env[k.decode("utf-8", errors="replace")] = v.decode("utf-8", errors="replace")
    except OSError:
        pass
    return env


def detect_flatpak_id(pid: int) -> str | None:
    try:
        cgroup = Path(f"/proc/{pid}/cgroup").read_text(encoding="utf-8", errors="replace")
        m = FLATPAK_CGROUP_RE.search(cgroup)
        if m:
            return m.group(1)
    except OSError:
        pass
    env = read_proc_environ(pid)
    fp_id = env.get("FLATPAK_ID", "").strip()
    return fp_id or None


def detect_snap_name(pid: int) -> str | None:
    env = read_proc_environ(pid)
    snap = (env.get("SNAP_INSTANCE_NAME") or env.get("SNAP_NAME") or "").strip()
    if snap and Path(f"/snap/bin/{snap}").exists():
        return snap
    return None


def find_terminal_cwd(pid: int) -> str | None:
    """Find working directory of the foreground child shell of a terminal PID."""
    try:
        children_file = Path(f"/proc/{pid}/task/{pid}/children")
        if children_file.exists():
            child_pids = [int(x) for x in children_file.read_text().split() if x.isdigit()]
            for cpid in reversed(child_pids):
                cwd = os.readlink(f"/proc/{cpid}/cwd")
                if os.path.isdir(cwd):
                    return cwd
    except (OSError, ValueError):
        pass
    try:
        cwd = os.readlink(f"/proc/{pid}/cwd")
        if os.path.isdir(cwd):
            return cwd
    except OSError:
        pass
    return None


def clean_desktop_exec(exec_str: str) -> list[str]:
    """Parse a .desktop Exec= line and strip XDG/Flatpak field codes."""
    try:
        parts = shlex.split(exec_str)
    except ValueError:
        parts = exec_str.split()

    cleaned: list[str] = []
    for tok in parts:
        if tok in XDG_FIELD_CODES:
            continue
        if tok.startswith("--app-run-on-os-login-mode="):
            continue
        # Remove inline %u/%U/%f/%F if attached
        if len(tok) == 2 and tok.startswith("%"):
            continue
        cleaned.append(tok)
    return cleaned


class DesktopIndex:
    """Lazy index of .desktop files for mapping WM classes to launch commands."""

    def __init__(self) -> None:
        self.by_wmclass: dict[str, list[str]] = {}
        self.by_stem: dict[str, list[str]] = {}
        self.by_exec_base: dict[str, list[str]] = {}
        self.by_tail: dict[str, list[str]] = {}
        self._loaded = False

    def load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        # Iterate from lowest priority to highest priority so higher priority overrides
        for d in reversed(DESKTOP_DIRS):
            if not d.is_dir():
                continue
            try:
                files = sorted(d.glob("*.desktop"))
            except OSError:
                continue
            for path in files:
                self._index_file(path)

    def _index_file(self, path: Path) -> None:
        parser = configparser.RawConfigParser(interpolation=None, strict=False)
        try:
            parser.read(path, encoding="utf-8")
        except (OSError, configparser.Error):
            return
        if not parser.has_section("Desktop Entry"):
            return
        sec = parser["Desktop Entry"]
        if sec.get("Type", "").strip() != "Application":
            return
        if sec.get("Hidden", "").strip().lower() == "true":
            return
        exec_raw = sec.get("Exec", "").strip()
        if not exec_raw:
            return
        cmd = clean_desktop_exec(exec_raw)
        if not cmd:
            return

        no_display = sec.get("NoDisplay", "").strip().lower() == "true"

        def store(mapping: dict[str, list[str]], key: str) -> None:
            k = key.strip().lower()
            if not k:
                return
            if no_display and k in mapping:
                return
            mapping[k] = cmd

        stem = path.stem.lower()
        store(self.by_stem, stem)
        if "." in stem:
            store(self.by_tail, stem.rsplit(".", 1)[-1])

        wmclass = sec.get("StartupWMClass", "").strip()
        if wmclass:
            store(self.by_wmclass, wmclass)

        # Find executable basename (skip leading `env VAR=VAL`)
        exe_tok = cmd[0]
        if os.path.basename(exe_tok) == "env":
            for tok in cmd[1:]:
                if "=" not in tok:
                    exe_tok = tok
                    break
        exe_base = os.path.basename(exe_tok).lower()
        if exe_base and exe_base not in ("flatpak", "snap", "sh", "bash"):
            store(self.by_exec_base, exe_base)

    def lookup(self, *names: str) -> list[str] | None:
        self.load()
        candidates = [n.strip().lower() for n in names if n and n.strip()]
        for name in candidates:
            if name in self.by_wmclass:
                return list(self.by_wmclass[name])
        for name in candidates:
            if name in self.by_stem:
                return list(self.by_stem[name])
        for name in candidates:
            if name in self.by_exec_base:
                return list(self.by_exec_base[name])
        for name in candidates:
            if name in self.by_tail:
                return list(self.by_tail[name])
        return None


def read_chrome_local_state() -> tuple[list[str], str]:
    """Return (last_active_profiles, last_used) from Chrome's Local State."""
    state_file = CHROME_USER_DATA_DIR / "Local State"
    try:
        data = json.loads(state_file.read_text(encoding="utf-8"))
        prof = data.get("profile") or {}
        active = [p for p in (prof.get("last_active_profiles") or []) if isinstance(p, str)]
        last_used = prof.get("last_used") if isinstance(prof.get("last_used"), str) else ""
        return active, last_used
    except (OSError, json.JSONDecodeError):
        return [], ""


def load_chrome_profile_session_bytes(profiles: list[str]) -> dict[str, bytes]:
    """Read the newest Sessions/Session_* file for each candidate Chrome profile."""
    result: dict[str, bytes] = {}
    for prof in profiles:
        sess_dir = CHROME_USER_DATA_DIR / prof / "Sessions"
        if not sess_dir.is_dir():
            continue
        try:
            files = sorted(
                sess_dir.glob("Session_*"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if files:
                result[prof] = files[0].read_bytes()
        except OSError:
            pass
    return result


def match_chrome_profile_for_title(
    title: str,
    profile_sessions: dict[str, bytes],
) -> str | None:
    """Identify which Chrome profile owns a window by matching its tab title in Session_*."""
    clean = re.sub(r"\s*-\s*Google Chrome$", "", title).strip()
    if not clean or clean in ("New Tab", "Untitled", "Google Chrome"):
        return None
    probes = [clean]
    if len(clean) > 40:
        probes.append(clean[:40])
    if " - " in clean:
        probes.append(clean.split(" - ")[0].strip())

    for probe in probes:
        if len(probe) < 4:
            continue
        u16 = probe.encode("utf-16le", errors="ignore")
        u8 = probe.encode("utf-8", errors="ignore")
        hits = [
            prof
            for prof, blob in profile_sessions.items()
            if (u16 and u16 in blob) or (u8 and u8 in blob)
        ]
        if len(hits) == 1:
            return hits[0]
    return None


def resolve_thunar_command(client: dict[str, Any]) -> list[str]:
    """Resolve Thunar command including the currently open folder when detectable."""
    title = (client.get("title") or "").strip()
    folder = re.sub(r"\s*-\s*Thunar$", "", title).strip()
    if folder:
        if folder == "~" or folder.startswith("~/"):
            candidate = Path(os.path.expanduser(folder))
            if candidate.is_dir():
                return ["thunar", str(candidate)]
        elif folder.startswith("/"):
            candidate = Path(folder)
            if candidate.is_dir():
                return ["thunar", str(candidate)]
        else:
            candidate = Path.home() / folder
            if candidate.is_dir():
                return ["thunar", str(candidate)]
    return ["thunar"]


def resolve_chrome_command(pid: int, cls: str, profile_override: str | None = None) -> list[str]:
    chrome_bin = (
        shutil.which("google-chrome-stable")
        or shutil.which("google-chrome")
        or "/opt/google/chrome/google-chrome"
    )
    cmd = [chrome_bin]
    cmdline = read_proc_cmdline(pid)
    has_profile = False
    for arg in cmdline[1:]:
        if arg.startswith("--profile-directory="):
            has_profile = True
            cmd.append(arg)
        elif arg.startswith("--class="):
            cmd.append(arg)
    if not has_profile and profile_override:
        cmd.append(f"--profile-directory={profile_override}")
    if cls.lower() in ("chrome-personal", "chrome-work") and not any(
        a.startswith("--class=") for a in cmd
    ):
        cmd.append(f"--class={cls}")
    return cmd


def binary_available(cmd: list[str]) -> bool:
    if not cmd:
        return False
    exe = cmd[0]
    if os.path.isabs(exe):
        return os.path.isfile(exe) and os.access(exe, os.X_OK)
    return shutil.which(exe) is not None


def resolve_client_command(
    client: dict[str, Any],
    desktop_index: DesktopIndex,
    chrome_profile: str | None = None,
) -> list[str] | None:
    cls = (client.get("class") or "").strip()
    init_cls = (client.get("initialClass") or "").strip()
    pid = int(client.get("pid") or 0)
    if not cls and not init_cls and pid > 0:
        cls = read_proc_comm(pid)
    cls_lower = cls.lower()
    init_lower = init_cls.lower()

    # 1. Chrome PWA (e.g., chrome-hnpfjngllnobngcgfapefoaidbinmjnm-Default -> WhatsApp Web)
    for candidate in (cls, init_cls):
        m = CHROME_PWA_RE.match(candidate)
        if m:
            found = desktop_index.lookup(candidate)
            if found and binary_available(found):
                return found
            chrome_bin = (
                shutil.which("google-chrome-stable")
                or shutil.which("google-chrome")
                or "/opt/google/chrome/google-chrome"
            )
            return [chrome_bin, f"--profile-directory={m.group(2)}", f"--app-id={m.group(1)}"]

    # 2. Regular Google Chrome (with per-window profile resolution)
    if cls_lower in ("google-chrome", "chrome-personal", "chrome-work") or cls_lower.startswith(
        "google-chrome-"
    ):
        return resolve_chrome_command(pid, cls, profile_override=chrome_profile)

    # 3. Flatpak apps (Discord, Obsidian, Steam, OBS, Remmina, etc.)
    if pid > 0:
        fp_id = detect_flatpak_id(pid)
        if fp_id and shutil.which("flatpak"):
            return ["flatpak", "run", fp_id]

    # 4. Snap apps
    if pid > 0:
        snap_name = detect_snap_name(pid)
        if snap_name:
            return [f"/snap/bin/{snap_name}"]

    # 5. Kitty / terminal working directory preservation
    if cls_lower == "kitty" and shutil.which("kitty"):
        cwd = find_terminal_cwd(pid) if pid > 0 else None
        if cwd and cwd != str(Path.home()):
            return ["kitty", "--directory", cwd]
        return ["kitty"]

    # 5b. Thunar exact open directory preservation
    if cls_lower == "thunar" and shutil.which("thunar"):
        return resolve_thunar_command(client)

    # 6. Known app overrides
    for key in (cls_lower, init_lower):
        if key in KNOWN_CLASS_COMMANDS:
            cmd = list(KNOWN_CLASS_COMMANDS[key])
            if binary_available(cmd):
                return cmd

    # 7. .desktop file lookup
    found = desktop_index.lookup(cls, init_cls)
    if found and binary_available(found):
        return found

    # 8. Direct executable name on PATH
    for key in (cls_lower, init_lower):
        if key and "/" not in key and key not in GENERIC_INTERPRETERS:
            resolved = shutil.which(key)
            if resolved:
                return [key]

    # 9. Fallback to /proc/<pid>/exe if it's a standalone app binary
    if pid > 0:
        try:
            exe = os.readlink(f"/proc/{pid}/exe").removesuffix(" (deleted)")
            base = os.path.basename(exe).lower()
            if exe and os.path.isfile(exe) and base not in GENERIC_INTERPRETERS:
                return [exe]
        except OSError:
            pass

    return None


def should_ignore_client(client: dict[str, Any], dropterm_addr: str) -> bool:
    if not client.get("mapped", False) or client.get("hidden", False):
        return True

    ws = client.get("workspace") or {}
    ws_name = str(ws.get("name") or "")
    ws_id = int(ws.get("id") or 0)
    if ws_name.startswith("special:") or ws_id < 0:
        return True

    addr = str(client.get("address") or "").lower()
    if dropterm_addr and addr == dropterm_addr:
        return True

    cls = (client.get("class") or "").strip().lower()
    init_cls = (client.get("initialClass") or "").strip().lower()
    title = (client.get("title") or "").strip()
    pid = int(client.get("pid") or 0)

    if not cls and not init_cls:
        comm = read_proc_comm(pid).lower() if pid > 0 else ""
        if not comm or comm in IGNORED_CLASSES:
            return True
        cls = comm
    if cls in IGNORED_CLASSES or init_cls in IGNORED_CLASSES:
        return True
    if any(cls.startswith(p) or init_cls.startswith(p) for p in IGNORED_CLASS_PREFIXES):
        return True
    if title in IGNORED_TITLES:
        return True

    return False


def capture_session() -> dict[str, Any] | None:
    clients = hyprctl_json("clients")
    if clients is None:
        return None

    active_ws_obj = hyprctl_json("activeworkspace") or {}
    active_ws_id = active_ws_obj.get("id")
    if not isinstance(active_ws_id, int) or active_ws_id <= 0:
        active_ws_id = 1

    dropterm_addr = read_dropterm_addr()
    desktop_index = DesktopIndex()

    # Sort by workspace id, then focusHistoryID (most recently used first within ws)
    clients_sorted = sorted(
        clients,
        key=lambda c: (
            int((c.get("workspace") or {}).get("id") or 999),
            int(c.get("focusHistoryID") or 999),
        ),
    )

    # Pre-match regular Google Chrome windows to their Chrome profiles
    visible_clients = [c for c in clients_sorted if not should_ignore_client(c, dropterm_addr)]
    chrome_clients = [
        c
        for c in visible_clients
        if (c.get("class") or "").strip().lower() in ("google-chrome", "chrome-personal", "chrome-work")
        or (c.get("class") or "").strip().lower().startswith("google-chrome-")
    ]
    chrome_profile_by_addr: dict[str, str] = {}
    if chrome_clients:
        active_profiles, last_used_profile = read_chrome_local_state()
        candidate_profiles = list(dict.fromkeys(active_profiles + ([last_used_profile] if last_used_profile else [])))
        profile_sessions = load_chrome_profile_session_bytes(candidate_profiles)

        matched_profiles: set[str] = set()
        unmatched_clients: list[dict[str, Any]] = []
        for c in chrome_clients:
            addr = str(c.get("address") or "")
            prof = match_chrome_profile_for_title(str(c.get("title") or ""), profile_sessions)
            if prof:
                chrome_profile_by_addr[addr] = prof
                matched_profiles.add(prof)
            else:
                unmatched_clients.append(c)

        remaining_active = [p for p in active_profiles if p not in matched_profiles]
        for c in unmatched_clients:
            addr = str(c.get("address") or "")
            if remaining_active:
                chrome_profile_by_addr[addr] = remaining_active.pop(0)
            elif last_used_profile:
                chrome_profile_by_addr[addr] = last_used_profile

    apps: list[dict[str, Any]] = []
    seen_single_instance: set[tuple[str, ...]] = set()

    for client in visible_clients:
        addr = str(client.get("address") or "")
        cmd = resolve_client_command(
            client,
            desktop_index,
            chrome_profile=chrome_profile_by_addr.get(addr),
        )
        if not cmd:
            log(f"Skipping unresolved window class={client.get('class')!r} pid={client.get('pid')}")
            continue

        cls = (client.get("class") or client.get("initialClass") or "").strip()
        if not cls:
            pid = int(client.get("pid") or 0)
            cls = read_proc_comm(pid) if pid > 0 else os.path.basename(cmd[0])
        cls_lower = cls.lower()
        ws = client.get("workspace") or {}
        ws_id = int(ws.get("id") or 1)

        cmd_key = tuple(cmd)
        if cls_lower not in MULTI_INSTANCE_CLASSES:
            if cmd_key in seen_single_instance:
                continue
            seen_single_instance.add(cmd_key)

        apps.append(
            {
                "class": cls,
                "title": (client.get("title") or "")[:120],
                "workspace": ws_id,
                "cmd": cmd,
            }
        )

    return {
        "version": 1,
        "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "active_workspace": active_ws_id,
        "apps": apps,
    }


def write_session_atomic(session: dict[str, Any]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = SESSION_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(session, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, SESSION_FILE)


def load_session() -> dict[str, Any] | None:
    if not SESSION_FILE.exists():
        return None
    try:
        return json.loads(SESSION_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def graceful_close_browsers(timeout: float = 1.8) -> None:
    """Ask Chrome to exit cleanly so it writes exit_type=Normal and auto-restores tabs."""
    clients = hyprctl_json("clients") or []
    chrome_pids: set[int] = set()
    for c in clients:
        cls = (c.get("class") or "").lower()
        pid = int(c.get("pid") or 0)
        if pid > 0 and (cls == "google-chrome" or cls.startswith("chrome-")):
            chrome_pids.add(pid)
    if not chrome_pids:
        return
    for pid in chrome_pids:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        alive = False
        for pid in chrome_pids:
            try:
                os.kill(pid, 0)
                alive = True
            except OSError:
                pass
        if not alive:
            log("graceful_close: Chrome exited cleanly")
            return
        time.sleep(0.08)
    log("graceful_close: Chrome wait timed out; continuing shutdown")


def cmd_save(freeze: bool = False, quiet: bool = False, graceful_close: bool = False) -> int:
    if freeze:
        write_freeze()

    session = capture_session()
    if session is None:
        log("save: failed to query hyprctl clients")
        if not quiet:
            print("Failed to query Hyprland clients.", file=sys.stderr)
        return 1

    write_session_atomic(session)
    app_names = [f"{a['class']}(ws:{a['workspace']})" for a in session["apps"]]
    log(f"Saved session ({len(app_names)} apps, freeze={freeze}): {', '.join(app_names) or 'none'}")
    if not quiet:
        print(f"Saved {len(session['apps'])} app(s) to {SESSION_FILE}:")
        for app in session["apps"]:
            print(f"  [ws {app['workspace']}] {app['class']} -> {shlex.join(app['cmd'])}")
        if freeze:
            print(f"Freeze active for {int(FREEZE_DURATION_SECONDS)}s.")
    if graceful_close:
        graceful_close_browsers()
    return 0


def current_open_classes() -> set[str]:
    clients = hyprctl_json("clients") or []
    result: set[str] = set()
    dropterm_addr = read_dropterm_addr()
    for c in clients:
        if should_ignore_client(c, dropterm_addr):
            continue
        cls = (c.get("class") or "").strip().lower()
        if cls:
            result.add(cls)
    return result


def cmd_restore(dry_run: bool = False, wait_startup: bool = False) -> int:
    session = load_session()
    if not session:
        log("restore: no saved session file found")
        if dry_run:
            print("No saved session found.")
        return 0

    apps = session.get("apps") or []
    if not apps:
        log("restore: saved session is empty (0 apps)")
        if dry_run:
            print("Saved session is empty (no apps to restore).")
        return 0

    if wait_startup and not dry_run:
        time.sleep(STARTUP_DELAY_SECONDS)

    already_open = current_open_classes()
    launched = 0

    for app in apps:
        cmd = app.get("cmd")
        cls = (app.get("class") or "").strip()
        cls_lower = cls.lower()
        ws = app.get("workspace", 1)
        if not isinstance(cmd, list) or not cmd:
            continue

        if not binary_available(cmd):
            log(f"restore: skipping unavailable command: {cmd}")
            if dry_run:
                print(f"  [SKIP missing binary] {cls} -> {shlex.join(cmd)}")
            continue

        if cls_lower not in MULTI_INSTANCE_CLASSES and cls_lower in already_open:
            log(f"restore: skipping already-open app: {cls}")
            if dry_run:
                print(f"  [SKIP already open] {cls} -> {shlex.join(cmd)}")
            continue

        def _lua_str(s: str) -> str:
            escaped = (
                s.replace("\\", "\\\\")
                .replace('"', '\\"')
                .replace("\n", "\\n")
                .replace("\r", "\\r")
            )
            return f'"{escaped}"'

        cmd_str = shlex.join(cmd)
        if isinstance(ws, int) and ws > 0:
            lua_exec = f'hl.exec_cmd({_lua_str(cmd_str)}, {{ workspace = "{ws} silent" }})'
        else:
            lua_exec = f"hl.exec_cmd({_lua_str(cmd_str)})"

        if dry_run:
            print(f"  hyprctl eval {shlex.quote(lua_exec)}")
        else:
            log(f"restore: launching {lua_exec}")
            run_cmd(["hyprctl", "eval", lua_exec], timeout=5.0)
            launched += 1
            # Give Chrome a tiny extra beat so subsequent profiles / PWAs join its singleton cleanly
            stagger = 1.2 if cls_lower.startswith(("google-chrome", "chrome-")) else LAUNCH_STAGGER_SECONDS
            time.sleep(stagger)

    active_ws = session.get("active_workspace")
    if isinstance(active_ws, int) and active_ws > 0:
        lua_ws = f"hl.dsp.focus({{ workspace = {active_ws} }})"
        if dry_run:
            print(f"  hyprctl dispatch {shlex.quote(lua_ws)}")
        elif launched > 0:
            run_cmd(["hyprctl", "dispatch", lua_ws], timeout=3.0)

    return 0


def daemon_is_running() -> int | None:
    if not PID_FILE.exists():
        return None
    try:
        pid = int(PID_FILE.read_text().strip())
        os.kill(pid, 0)
        cmdline = " ".join(read_proc_cmdline(pid))
        if "hypr-session" in cmdline:
            return pid
    except (OSError, ValueError):
        pass
    return None


def cmd_status() -> int:
    pid = daemon_is_running()
    print(f"Daemon:  {'running (PID ' + str(pid) + ')' if pid else 'not running'}")
    print(f"Frozen:  {'yes' if is_frozen() else 'no'}")
    print(f"Session: {SESSION_FILE}")
    session = load_session()
    if not session:
        print("Saved apps: (none — no session file yet)")
        return 0
    apps = session.get("apps") or []
    print(f"Saved at: {session.get('saved_at', 'unknown')} | Active workspace: {session.get('active_workspace', 1)}")
    print(f"Saved apps ({len(apps)}):")
    for app in apps:
        print(f"  [ws {app.get('workspace', 1)}] {app.get('class', '?')} -> {shlex.join(app.get('cmd', []))}")
    return 0


def get_hypr_socket2_path() -> Path | None:
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    runtime = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    if not sig:
        # Try to discover the newest Hyprland instance directory
        hypr_dir = Path(runtime) / "hypr"
        if hypr_dir.is_dir():
            candidates = sorted(
                (p for p in hypr_dir.iterdir() if (p / ".socket2.sock").exists()),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
            if candidates:
                os.environ["HYPRLAND_INSTANCE_SIGNATURE"] = candidates[0].name
                return candidates[0] / ".socket2.sock"
        return None
    sock = Path(runtime) / "hypr" / sig / ".socket2.sock"
    return sock if sock.exists() else None


def cmd_daemon(skip_restore: bool = False) -> int:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    lock_fh = PID_FILE.open("a+", encoding="utf-8")
    try:
        fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        log("daemon: another instance is already running, exiting")
        return 0

    lock_fh.seek(0)
    lock_fh.truncate()
    lock_fh.write(f"{os.getpid()}\n")
    lock_fh.flush()

    shutting_down = threading.Event()
    timer_lock = threading.Lock()
    pending_timer: list[threading.Timer | None] = [None]
    busctl_proc: list[subprocess.Popen[str] | None] = [None]

    def cancel_pending_timer() -> None:
        with timer_lock:
            if pending_timer[0] is not None:
                pending_timer[0].cancel()
                pending_timer[0] = None

    def mark_shutting_down(reason: str) -> None:
        if not shutting_down.is_set():
            shutting_down.set()
            cancel_pending_timer()
            write_freeze()
            log(f"daemon: shutdown guard triggered ({reason}); freezing saved session")

    def handle_signal(signum: int, _frame: Any) -> None:
        mark_shutting_down(f"signal {signum}")

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGHUP, handle_signal)

    # Clear any stale freeze left over from the previous shutdown
    clear_freeze()
    log(f"daemon: started (PID {os.getpid()}, skip_restore={skip_restore})")

    # Phase 1: Restore previous session before starting live tracking
    if not skip_restore:
        cmd_restore(dry_run=False, wait_startup=True)
        # Wait for restored apps to map before enabling live saves
        deadline = time.monotonic() + RESTORE_GRACE_SECONDS
        while time.monotonic() < deadline and not shutting_down.is_set():
            time.sleep(0.25)

    if shutting_down.is_set():
        return 0

    # Background thread: listen to systemd-logind PrepareForShutdown signal (works as non-root via gdbus)
    def watch_logind_shutdown() -> None:
        if not shutil.which("gdbus"):
            return
        try:
            proc = subprocess.Popen(
                [
                    "gdbus",
                    "monitor",
                    "--system",
                    "--dest",
                    "org.freedesktop.login1",
                    "--object-path",
                    "/org/freedesktop/login1",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
            )
            busctl_proc[0] = proc
            assert proc.stdout is not None
            for line in proc.stdout:
                if shutting_down.is_set():
                    break
                if "PrepareForShutdown" in line and "true" in line.lower():
                    mark_shutting_down("logind PrepareForShutdown(true)")
                    break
        except OSError:
            pass

    logind_thread = threading.Thread(target=watch_logind_shutdown, daemon=True)
    logind_thread.start()

    def do_debounced_save() -> None:
        if shutting_down.is_set() or is_frozen() or is_system_shutting_down():
            log("daemon: skipped save (shutdown/freeze active)")
            return
        session = capture_session()
        if session is None:
            return
        # Double-check after hyprctl call in case shutdown started mid-query
        if shutting_down.is_set() or is_frozen() or is_system_shutting_down():
            log("daemon: discarded save (shutdown/freeze started during query)")
            return
        write_session_atomic(session)
        app_names = [f"{a['class']}(ws:{a['workspace']})" for a in session["apps"]]
        log(f"daemon: auto-saved {len(app_names)} app(s): {', '.join(app_names) or 'none'}")

    def schedule_save() -> None:
        if shutting_down.is_set() or is_frozen():
            return
        with timer_lock:
            if pending_timer[0] is not None:
                pending_timer[0].cancel()
            t = threading.Timer(DEBOUNCE_SECONDS, do_debounced_save)
            t.daemon = True
            pending_timer[0] = t
            t.start()

    # Take an initial steady-state snapshot once restore grace period has passed
    if not SESSION_FILE.exists() or skip_restore:
        do_debounced_save()

    # Phase 2: Event-driven Hyprland IPC listener
    tracked_events = ("openwindow>>", "closewindow>>", "movewindow>>", "movewindowv2>>")

    while not shutting_down.is_set():
        sock_path = get_hypr_socket2_path()
        if not sock_path:
            log("daemon: Hyprland socket2 not found; exiting")
            break
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                s.settimeout(2.0)
                s.connect(str(sock_path))
                buf = ""
                while not shutting_down.is_set():
                    try:
                        chunk = s.recv(4096)
                    except socket.timeout:
                        continue
                    if not chunk:
                        # Socket closed -> Hyprland is exiting!
                        mark_shutting_down("Hyprland socket2 EOF")
                        break
                    buf += chunk.decode("utf-8", errors="replace")
                    while "\n" in buf:
                        line, buf = buf.split("\n", 1)
                        if line.startswith(tracked_events):
                            schedule_save()
                        elif line.startswith("windowtitlev2>>") and " - Thunar" in line:
                            schedule_save()
        except OSError as exc:
            if not shutting_down.is_set():
                log(f"daemon: socket error ({exc}); stopping to protect saved session")
                mark_shutting_down("socket error")
            break

    cancel_pending_timer()
    if busctl_proc[0] is not None:
        try:
            busctl_proc[0].terminate()
        except OSError:
            pass
    log("daemon: exited cleanly")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Hyprland automatic session save & restore")
    sub = parser.add_subparsers(dest="command", required=True)

    p_daemon = sub.add_parser("daemon", help="Restore saved session and track window changes")
    p_daemon.add_argument(
        "--no-restore",
        action="store_true",
        help="Start tracking immediately without restoring first",
    )

    p_save = sub.add_parser("save", help="Save currently open apps immediately")
    p_save.add_argument(
        "--freeze",
        action="store_true",
        help="Prevent background daemon from overwriting saved session during shutdown",
    )
    p_save.add_argument("--quiet", action="store_true")
    p_save.add_argument(
        "--graceful-close",
        action="store_true",
        help="Gracefully SIGTERM Chrome after saving so it flushes tabs cleanly before shutdown",
    )

    p_restore = sub.add_parser("restore", help="Restore apps from saved session")
    p_restore.add_argument("--dry-run", action="store_true", help="Print commands without launching")

    sub.add_parser("status", help="Show daemon status and saved session")

    args = parser.parse_args()
    if args.command == "daemon":
        return cmd_daemon(skip_restore=args.no_restore)
    if args.command == "save":
        return cmd_save(freeze=args.freeze, quiet=args.quiet, graceful_close=args.graceful_close)
    if args.command == "restore":
        return cmd_restore(dry_run=args.dry_run)
    if args.command == "status":
        return cmd_status()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
