-- Hyprland 0.57.2 main Lua configuration
-- Migrated from ~/.config/hypr/hyprland.conf (backup in ~/.config/hypr.bak-0.51)

require("lua.env")
require("lua.monitors")
require("lua.settings")
require("lua.decorations")
require("lua.animations")
require("lua.windowrules")
require("lua.keybinds")
require("lua.startup")

-- Push-to-talk: unmute mic on press, mute on release (backtick / grave key)
hl.bind("grave", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_SOURCE@ 0"))
hl.bind("grave", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_SOURCE@ 1"), { release = true })
hl.bind("SHIFT + grave", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_SOURCE@ 0"))
hl.bind("SHIFT + grave", hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_SOURCE@ 1"), { release = true })
