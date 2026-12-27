# .dotfiles — Minimal Glass / Mahoraga Hyprland Rice (Debian Forky / Hyprland 0.57.2)

Personal Linux desktop rice, custom Wayland utilities, theming, power management, and system configs for **Debian GNU/Linux (forky/sid)** running **Hyprland 0.57.2** (Lua config) on Wayland.

Built around a **Minimal Dark Glass / Monochrome-Sage** aesthetic paired with dynamic **Wallust** colors, a live Mahoraga video wallpaper (`mpvpaper`), and a custom C/OpenGL audio-reactive Wayland shader wallpaper (**Ember**).

---

## What's Inside

| Directory | Contents |
| --- | --- |
| `home/` | `.zshrc`, `.zprofile`, `.bashrc`, `.profile`, `.gtkrc-2.0` |
| `config/hypr/` | Hyprland **0.57.2 Lua config** (`hyprland.lua` + `lua/{animations,decorations,env,keybinds,monitors,settings,startup,windowrules}.lua`), `hyprlock`, `hypridle`, `xdph.conf`, custom **GTK4 popups** (`audio.py`, `wifi.py`, `bluetooth.py`, `share-picker.py`), **Wayland OSD** (`scripts/osd.py`), **dynamic session daemon** (`UserScripts/hypr-session.py`), **power-mode daemon & system power tweaks** (`UserScripts/power-mode-daemon.py`, `apply-system-power-tweaks.sh`), lockscreen blur wrapper (`HyprlockWrapper.sh`, `LockBlurOverlay.py`), and SDDM Mahoraga installer |
| `config/waybar/` | `[TOP] Minimal Glass` layout + `[Wallust] Minimal Glass.css`, custom modules, plus fallback presets |
| `config/rofi/` | `MinimalGlass.rasi`, shared font config, and theme presets |
| `config/swaync/` | Minimal dark glass notification center (`config.json`, `style.css`, `scripts/quick-toggles.sh`) |
| `config/wlogout/` | Custom logout overlay (`layout`, `style.css`, minimal SVG icons) |
| `config/kitty/` | Translucent Kitty setup + `MinimalMahoraga.conf` & Wallust theme |
| `config/wallust/` | Wallust templates for Hyprland, Waybar, Rofi, Kitty, SwayNC, Cava, and Quickshell |
| `config/starship.toml` | Minimal dark monochrome Starship prompt |
| `config/fastfetch/` | `config-minimal.jsonc` (paired with `pokemon-colorscripts`) |
| `config/btop/`, `config/cava/` | `minimal_dark.theme` for `btop`; `cava` config + GLSL shaders |
| `config/gtk-3.0/`, `config/gtk-4.0/` | Unified dark GTK3/GTK4 styling + `nwg-look` & `xsettingsd` |
| `config/Kvantum/`, `config/qt5ct/`, `config/qt6ct/` | Custom **MinimalGlassDark** Kvantum theme, `MinimalDark` Qt5/Qt6 color schemes & QSS, `kdeglobals`, `dolphinrc`, and KDE `MinimalDark.colors` |
| `config/chrome-rice/`, `config/chrome-flags.conf` | Unpacked Chrome MV3 **Minimal Obsidian Sage** theme, **Minimal Obsidian New Tab** & Google Search dark theme, plus Wayland + VA-API GPU decode flags |
| `config/spicetify/` | `config-xpui.ini`, `marketplace` app/theme, and `no-hazy-bg.js` extension (keeps Spotify transparent so Hyprland blurs your live wallpaper) |
| `config/ags/`, `config/quickshell/`, `config/Thunar/`, `config/xfce4/`, `config/fish/`, `config/swappy/`, `config/nwg-displays/`, `config/MangoHud/`, `config/autostart/`, `config/systemd/user/` | Supporting Wayland widgets, file manager, shell, screenshot, gaming configs, `localsearch-3` autostart override, and `swaync.service` user mask |
| `ember-wallpaper/` | Custom C + OpenGL/EGL `wlr-layer-shell` audio-reactive live shader wallpaper (`src/`, `protocols/`, `Makefile`, `ember-studio.py`, `ember-toggle.sh`, `preset.json`) |
| `local/share/` | `ember-studio.desktop`, KDE `MinimalDark.colors`, and `nwg-look/gsettings` |
| `themes/` | `Flat-Remix-GTK-Blue-Dark` & `Flat-Remix-GTK-Blue-Light` |
| `wallpapers/` | Active `divine-general-mahoraga.1920x1080.mp4`, `video-frame.jpg`, `HaloSunrise.png`, and `Dynamic-Wallpapers/` *(large 34 MB / 88 MB videos excluded to keep the repo fast)* |
| `system/` | `/etc/sddm.conf`, **SilentSDDM** (`mahoraga.conf` + `mahoraga.mp4/jpg`), `simple_sddm_2`, `/etc/default/grub`, **Elegant-mojave-blur** GRUB theme, `/etc/keyd/default.conf`, `/etc/tlp.d/01-custom.conf`, and `LyraB-cursors` |
| `packages/` | Snapshots of installed `apt` manual packages, Flatpaks, Snaps, custom `/usr/local/bin` builds, installed fonts, and Oh-My-Zsh plugins |

---

## Quick Start

### Clone
```bash
git clone https://github.com/AliZahidd21/.dotfiles.git ~/.dotfiles
cd ~/.dotfiles
```

### Install
Existing configs are automatically backed up to `~/.dotfiles-backup-<timestamp>/` before anything is overwritten.

```bash
# Preview changes without touching anything
./install.sh --all --dry-run

# Install user configs, scripts, themes, and ~/.local/share assets (no sudo)
./install.sh --user

# Also install & compile ~/ember-wallpaper and copy wallpapers
./install.sh --user --ember --wallpapers

# Full install including SDDM, GRUB, keyd, and LyraB-cursors (prompts for sudo)
./install.sh --all
```

### Sync Live Changes Back to This Repo
Whenever you tweak your rice, run:
```bash
cd ~/.dotfiles
./sync.sh
git status
git add -A && git commit -m "Update rice configs" && git push
```

---

## Post-Install Notes

1. **Chrome Rice**: Go to `chrome://extensions`, enable **Developer mode**, and click **Load unpacked** on both:
   - `~/.config/chrome-rice/theme`
   - `~/.config/chrome-rice/newtab`
2. **Spotify / Spicetify**: After installing Spicetify, run `spicetify apply`.
3. **Keyd & GRUB** (after `./install.sh --system`):
   ```bash
   sudo update-grub
   sudo systemctl enable --now keyd && sudo keyd reload
   ```
4. **Custom-Built Binaries (`/usr/local/bin`)**: On Debian 13, core components (`Hyprland`, `hyprlock`, `hypridle`, `mpvpaper`, `wallust`, `rofi`, `ags`, `keyd`, `pokemon-colorscripts`) were built from source — see `packages/local-bin-custom.txt` and `packages/fonts.txt` (notably **JetBrainsMono Nerd Font**, **Fira Code**, **Material Design Icons**, and **Papirus** icons).
