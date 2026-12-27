-- Startup applications (migrated from UserConfigs/Startup_Apps.conf)

local home = os.getenv("HOME")
local scriptsDir = home .. "/.config/hypr/scripts"
local userScripts = home .. "/.config/hypr/UserScripts"

hl.on("hyprland.start", function()
    -- Wallpaper daemon
    hl.exec_cmd("swww-daemon --format xrgb")

    -- DBus & systemd activation environment
    hl.exec_cmd("dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP")
    hl.exec_cmd("systemctl --user import-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP")

    -- Initialize dropdown terminal
    hl.exec_cmd(scriptsDir .. "/Dropterminal.sh kitty &")

    -- Polkit authentication agent
    hl.exec_cmd(scriptsDir .. "/Polkit.sh")

    -- Shell components
    hl.exec_cmd("swaync")
    hl.exec_cmd("ags")
    hl.exec_cmd("waybar")
    hl.exec_cmd("python3 " .. scriptsDir .. "/osd.py --daemon")

    -- Clipboard manager
    hl.exec_cmd("wl-paste --type text --watch cliphist store")
    hl.exec_cmd("wl-paste --type image --watch cliphist store")

    -- Idle daemon (triggers live-blurred hyprlock)
    hl.exec_cmd("hypridle")

    -- Session & power mode daemons
    hl.exec_cmd(userScripts .. "/hypr-session.py daemon")
    hl.exec_cmd("python3 " .. userScripts .. "/power-mode-daemon.py --daemon")
end)
