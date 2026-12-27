-- Minimal Dark Glass decorations (migrated from UserConfigs/UserDecorations.conf)
-- Harmonized with SwayNC, GTK4 popups, Hyprlock, and Mahoraga monochrome aesthetic

hl.config({
    general = {
        border_size = 2,
        gaps_in     = 5,
        gaps_out    = 10,

        col = {
            active_border   = { colors = { "rgba(d0d2cf66)", "rgba(797f7644)" }, angle = 45 },
            inactive_border = "rgba(d0d2cf14)",
        },
    },

    decoration = {
        rounding           = 12,
        active_opacity     = 1.0,
        inactive_opacity   = 0.96,
        fullscreen_opacity = 1.0,

        dim_inactive = true,
        dim_strength = 0.06,
        dim_special  = 0.72,

        shadow = {
            enabled        = true,
            range          = 20,
            render_power   = 3,
            offset         = { 0, 4 },
            color          = "rgba(05060888)",
            color_inactive = "rgba(05060844)",
        },

        blur = {
            enabled           = true,
            size              = 7,
            passes            = 3,
            noise             = 0.018,
            contrast          = 0.95,
            brightness        = 0.88,
            vibrancy          = 0.16,
            vibrancy_darkness = 0.2,
            ignore_opacity    = true,
            new_optimizations = true,
            special           = true,
            popups            = true,
        },
    },

    group = {
        col = {
            border_active   = "rgba(d0d2cf66)",
            border_inactive = "rgba(d0d2cf18)",
        },

        groupbar = {
            font_family = "Lato",
            font_size   = 11,
            col = {
                active   = "rgba(232329ee)",
                inactive = "rgba(121216cc)",
            },
            text_color = "rgba(f2f4f2ee)",
        },
    },
})
