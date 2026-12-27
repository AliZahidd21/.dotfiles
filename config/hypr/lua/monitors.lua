-- Monitor configuration (migrated from monitors.conf)

hl.monitor({
    output   = "eDP-1",
    mode     = "1920x1080@60.0",
    position = "0x0",
    scale    = 1.0,
})

-- Fallback for external monitors
hl.monitor({
    output   = "",
    mode     = "preferred",
    position = "auto",
    scale    = "auto",
})
