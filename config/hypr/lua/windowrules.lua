-- Window rules and layer rules (migrated from UserConfigs/WindowRules.conf)

---------------------------------
---- WINDOW RULE TAGS ----
---------------------------------

-- Browser tags
hl.window_rule({ name = "tag-browser-firefox",  match = { class = "^([Ff]irefox|org.mozilla.firefox|[Ff]irefox-esr|[Ff]irefox-bin)$" }, tag = "+browser" })
hl.window_rule({ name = "tag-browser-chrome",   match = { class = "^([Gg]oogle-chrome(-beta|-dev|-unstable)?)$" }, tag = "+browser" })
hl.window_rule({ name = "tag-browser-pwa",      match = { class = "^(chrome-.+-Default)$" }, tag = "+browser" })
hl.window_rule({ name = "tag-browser-chromium", match = { class = "^([Cc]hromium)$" }, tag = "+browser" })
hl.window_rule({ name = "tag-browser-edge",     match = { class = "^([Mm]icrosoft-edge(-stable|-beta|-dev|-unstable))$" }, tag = "+browser" })
hl.window_rule({ name = "tag-browser-brave",    match = { class = "^(Brave-browser(-beta|-dev|-unstable)?)$" }, tag = "+browser" })
hl.window_rule({ name = "tag-browser-thorium",  match = { class = "^([Tt]horium-browser|[Cc]achy-browser)$" }, tag = "+browser" })
hl.window_rule({ name = "tag-browser-zen",      match = { class = "^(zen-alpha|zen)$" }, tag = "+browser" })

-- Notification tags
hl.window_rule({ name = "tag-notif", match = { class = "^(swaync-control-center|swaync-notification-window|swaync-client|class)$" }, tag = "+notif" })

-- KooL settings tags
hl.window_rule({ name = "tag-kool-cheat",    match = { title = "^(KooL Quick Cheat Sheet)$" }, tag = "+KooL_Cheat" })
hl.window_rule({ name = "tag-kool-settings", match = { title = "^(KooL Hyprland Settings)$" }, tag = "+KooL_Settings" })
hl.window_rule({ name = "tag-kool-nwg",      match = { class = "^(nwg-displays|nwg-look)$" }, tag = "+KooL-Settings" })

-- Terminal tags
hl.window_rule({ name = "tag-terminal", match = { class = "^(Alacritty|kitty|kitty-dropterm)$" }, tag = "+terminal" })

-- Email tags
hl.window_rule({ name = "tag-email-thunderbird", match = { class = "^([Tt]hunderbird|org.gnome.Evolution)$" }, tag = "+email" })
hl.window_rule({ name = "tag-email-betterbird",  match = { class = "^(eu.betterbird.Betterbird)$" }, tag = "+email" })

-- Project tags
hl.window_rule({ name = "tag-projects-codium",    match = { class = "^(codium|codium-url-handler|VSCodium)$" }, tag = "+projects" })
hl.window_rule({ name = "tag-projects-vscode",    match = { class = "^([Cc]ode|VSCode|code-url-handler)$" }, tag = "+projects" })
hl.window_rule({ name = "tag-projects-jetbrains", match = { class = "^(jetbrains-.+)$" }, tag = "+projects" })

-- Screenshare tags
hl.window_rule({ name = "tag-screenshare", match = { class = "^(com.obsproject.Studio)$" }, tag = "+screenshare" })

-- IM tags
hl.window_rule({ name = "tag-im-discord",  match = { class = "^([Dd]iscord|[Ww]ebCord|[Vv]esktop)$" }, tag = "+im" })
hl.window_rule({ name = "tag-im-ferdium",  match = { class = "^([Ff]erdium)$" }, tag = "+im" })
hl.window_rule({ name = "tag-im-whatsapp", match = { class = "^([Ww]hatsapp-for-linux)$" }, tag = "+im" })
hl.window_rule({ name = "tag-im-zapzap",   match = { class = "^(ZapZap|com.rtosta.zapzap)$" }, tag = "+im" })
hl.window_rule({ name = "tag-im-telegram", match = { class = "^(org.telegram.desktop|io.github.tdesktop_x64.TDesktop)$" }, tag = "+im" })
hl.window_rule({ name = "tag-im-teams",    match = { class = "^(teams-for-linux)$" }, tag = "+im" })
hl.window_rule({ name = "tag-im-element",  match = { class = "^(im.riot.Riot|Element)$" }, tag = "+im" })

-- Game tags
hl.window_rule({ name = "tag-games-gamescope", match = { class = "^(gamescope)$" }, tag = "+games" })
hl.window_rule({ name = "tag-games-steamapp",  match = { class = "^(steam_app_\\d+)$" }, tag = "+games" })

-- Gamestore tags
hl.window_rule({ name = "tag-gamestore-steam",  match = { class = "^([Ss]team)$" }, tag = "+gamestore" })
hl.window_rule({ name = "tag-gamestore-lutris", match = { title = "^([Ll]utris)$" }, tag = "+gamestore" })
hl.window_rule({ name = "tag-gamestore-heroic", match = { class = "^(com.heroicgameslauncher.hgl)$" }, tag = "+gamestore" })

-- File-manager tags
hl.window_rule({ name = "tag-fm-main", match = { class = "^([Tt]hunar|org.gnome.Nautilus|[Pp]cmanfm-qt|org.kde.dolphin)$" }, tag = "+file-manager" })
hl.window_rule({ name = "tag-fm-warp", match = { class = "^(app.drey.Warp)$" }, tag = "+file-manager" })

-- Wallpaper tags
hl.window_rule({ name = "tag-wallpaper", match = { class = "^([Ww]aytrogen)$" }, tag = "+wallpaper" })

-- Multimedia tags
hl.window_rule({ name = "tag-multimedia",       match = { class = "^([Aa]udacious)$" }, tag = "+multimedia" })
hl.window_rule({ name = "tag-multimedia-video", match = { class = "^([Mm]pv|vlc)$" }, tag = "+multimedia_video" })

-- Settings tags
hl.window_rule({ name = "tag-settings-rog",       match = { title = "^(ROG Control)$" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-wihotspot", match = { class = "^(wihotspot(-gui)?)$" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-baobab",    match = { class = "^([Bb]aobab|org.gnome.[Bb]aobab)$" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-disks",     match = { class = "^(gnome-disks|wihotspot(-gui)?)$" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-kvantum",   match = { title = "(Kvantum Manager)" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-roller",    match = { class = "^(file-roller|org.gnome.FileRoller)$" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-nm-bt",     match = { class = "^(nm-applet|nm-connection-editor|blueman-manager)$" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-audio",     match = { class = "^(pavucontrol|org.pulseaudio.pavucontrol|com.saivert.pwvucontrol)$" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-qt-yad",    match = { class = "^(qt5ct|qt6ct|[Yy]ad)$" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-portal",    match = { class = "(xdg-desktop-portal-gtk)" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-polkit",    match = { class = "^(org.kde.polkit-kde-authentication-agent-1)$" }, tag = "+settings" })
hl.window_rule({ name = "tag-settings-rofi",      match = { class = "^([Rr]ofi)$" }, tag = "+settings" })

-- Viewer tags
hl.window_rule({ name = "tag-viewer-sysmon", match = { class = "^(gnome-system-monitor|org.gnome.SystemMonitor|io.missioncenter.MissionCenter)$" }, tag = "+viewer" })
hl.window_rule({ name = "tag-viewer-evince", match = { class = "^(evince)$" }, tag = "+viewer" })
hl.window_rule({ name = "tag-viewer-image",  match = { class = "^(eog|org.gnome.Loupe)$" }, tag = "+viewer" })

---------------------------------
---- OVERRIDES & IDLE ----
---------------------------------

hl.window_rule({ name = "video-override", match = { tag = "multimedia_video*" }, no_blur = true, opacity = "1.0" })
hl.window_rule({ name = "fullscreen-idle-inhibit", match = { fullscreen = true }, idle_inhibit = "fullscreen" })

---------------------------------
---- POSITION ----
---------------------------------

hl.window_rule({ name = "center-kool-cheat",    match = { tag = "KooL_Cheat*" }, center = true })
hl.window_rule({ name = "center-thunar-dialog", match = { class = "([Tt]hunar)", title = "negative:(.*[Tt]hunar.*)" }, center = true })
hl.window_rule({ name = "center-rog",           match = { title = "^(ROG Control)$" }, center = true })
hl.window_rule({ name = "center-kool-settings", match = { tag = "KooL-Settings*" }, center = true })
hl.window_rule({ name = "center-keybindings",   match = { title = "^(Keybindings)$" }, center = true })
hl.window_rule({ name = "center-pavucontrol",   match = { class = "^(pavucontrol|org.pulseaudio.pavucontrol|com.saivert.pwvucontrol)$" }, center = true })
hl.window_rule({ name = "center-whatsapp",      match = { class = "^([Ww]hatsapp-for-linux|ZapZap|com.rtosta.zapzap)$" }, center = true })
hl.window_rule({ name = "center-ferdium",       match = { class = "^([Ff]erdium)$" }, center = true })
hl.window_rule({ name = "move-pip",             match = { title = "^(Picture-in-Picture)$" }, move = "monitor_w*0.72 monitor_h*0.07" })

---------------------------------
---- WORKSPACE ASSIGNMENTS ----
---------------------------------

hl.window_rule({ name = "ws-chrome-personal", match = { class = "^chrome-personal$" }, workspace = "2 silent" })
hl.window_rule({ name = "ws-chrome-work",     match = { class = "^chrome-work$" }, workspace = "3 silent" })
hl.window_rule({ name = "ws-gamestore",       match = { tag = "gamestore*" }, workspace = "5 silent" })
hl.window_rule({ name = "ws-screenshare",     match = { tag = "screenshare*" }, workspace = "4 silent" })
hl.window_rule({ name = "ws-nautilus",        match = { class = "^(org\\.gnome\\.Nautilus)$" }, workspace = "4 silent" })
hl.window_rule({ name = "ws-virt-manager",    match = { class = "^(virt-manager)$" }, workspace = "6 silent" })
hl.window_rule({ name = "ws-virt-wrapped",    match = { class = "^(.virt-manager-wrapped)$" }, workspace = "6 silent" })
hl.window_rule({ name = "ws-discord",         match = { class = "^discord$" }, workspace = "7 silent" })
hl.window_rule({ name = "ws-whatsapp-web",    match = { title = "^WhatsApp Web$" }, workspace = "8 silent" })
hl.window_rule({ name = "ws-spotify-title",   match = { title = "^Spotify Premium$" }, workspace = "9 silent" })
hl.window_rule({ name = "ws-spotify-class",   match = { class = "^([Ss]potify)$" }, workspace = "9 silent" })
hl.window_rule({ name = "ws-games",           match = { tag = "games*" }, workspace = "10 silent" })
hl.window_rule({ name = "ws-obsidian",        match = { class = "^(obsidian)$" }, workspace = "5 silent" })

---------------------------------
---- FLOAT & DIALOGS ----
---------------------------------

hl.window_rule({ name = "float-kool-cheat",    match = { tag = "KooL_Cheat*" }, float = true })
hl.window_rule({ name = "float-wallpaper",     match = { tag = "wallpaper*" }, float = true })
hl.window_rule({ name = "float-settings",      match = { tag = "settings*" }, float = true })
hl.window_rule({ name = "float-viewer",        match = { tag = "viewer*" }, float = true })
hl.window_rule({ name = "float-kool-settings", match = { tag = "KooL-Settings*" }, float = true })
hl.window_rule({ name = "float-zoom",          match = { class = "([Zz]oom|onedriver|onedriver-launcher)$" }, float = true })
hl.window_rule({ name = "float-calculator",    match = { class = "(org.gnome.Calculator)", title = "(Calculator)" }, float = true })
hl.window_rule({ name = "float-mpv-clapper",   match = { class = "^(mpv|com.github.rafostar.Clapper)$" }, float = true })
hl.window_rule({ name = "float-qalculate",     match = { class = "^([Qq]alculate-gtk)$" }, float = true })
hl.window_rule({ name = "float-ferdium",       match = { class = "^([Ff]erdium)$" }, float = true })
hl.window_rule({ name = "float-pip",           match = { title = "^(Picture-in-Picture)$" }, float = true })

hl.window_rule({ name = "dialog-auth",           match = { title = "^(Authentication Required)$" }, float = true, center = true })
hl.window_rule({ name = "dialog-codium",         match = { class = "(codium|codium-url-handler|VSCodium)", title = "negative:(.*codium.*|.*VSCodium.*)" }, float = true })
hl.window_rule({ name = "dialog-heroic",         match = { class = "^(com.heroicgameslauncher.hgl)", title = "negative:(Heroic Games Launcher)" }, float = true })
hl.window_rule({ name = "dialog-steam",          match = { class = "^([Ss]team)$", title = "negative:^([Ss]team)$" }, float = true })
hl.window_rule({ name = "dialog-thunar",         match = { class = "([Tt]hunar)", title = "negative:(.*[Tt]hunar.*)" }, float = true })
hl.window_rule({ name = "dialog-dolphin",        match = { class = "^(org\\.kde\\.dolphin)$", title = "negative:(.*Dolphin.*)$" }, float = true, center = true })
hl.window_rule({ name = "dialog-add-folder",     match = { title = "^(Add Folder to Workspace)$" }, float = true, center = true, size = "monitor_w*0.70 monitor_h*0.60" })
hl.window_rule({ name = "dialog-save-as",        match = { title = "^(Save As)$" }, float = true, center = true, size = "monitor_w*0.70 monitor_h*0.60" })
hl.window_rule({ name = "dialog-open-files",     match = { initial_title = "(Open Files)" }, float = true, size = "monitor_w*0.70 monitor_h*0.60" })
hl.window_rule({ name = "dialog-sddm-bg",        match = { title = "^(SDDM Background)$" }, float = true, center = true, size = "monitor_w*0.16 monitor_h*0.12" })

---------------------------------
---- OPACITY ----
---------------------------------

hl.window_rule({ name = "opacity-browser",        match = { tag = "browser*" }, opacity = "1.0 0.96" })
hl.window_rule({ name = "opacity-chrome-newtab",  match = { class = "^([Gg]oogle-chrome(-beta|-dev|-unstable)?)$", title = "^(New Tab - Google Chrome)$" }, opacity = "0.80 override 0.74 override" })
hl.window_rule({ name = "opacity-projects",       match = { tag = "projects*" }, opacity = "0.96 0.92" })
hl.window_rule({ name = "opacity-antigravity",    match = { class = "^(antigravity-app|[Aa]ntigravity)$" }, opacity = "0.86 0.80" })
hl.window_rule({ name = "opacity-obsidian",       match = { class = "^(md\\.obsidian\\.Obsidian|[Oo]bsidian)$" }, opacity = "0.86 0.80" })
hl.window_rule({ name = "opacity-im",             match = { tag = "im*" }, opacity = "0.95 0.90" })
hl.window_rule({ name = "opacity-multimedia",     match = { tag = "multimedia*" }, opacity = "0.96 0.92" })
hl.window_rule({ name = "opacity-spotify",        match = { class = "^([Ss]potify)$" }, opacity = "0.82 0.76" })
hl.window_rule({ name = "opacity-file-manager",   match = { tag = "file-manager*" }, opacity = "0.94 0.88" })
hl.window_rule({ name = "opacity-terminal",       match = { tag = "terminal*" }, opacity = "0.90 0.84" })
hl.window_rule({ name = "opacity-settings",       match = { tag = "settings*" }, opacity = "0.94 0.88" })
hl.window_rule({ name = "opacity-viewer",         match = { tag = "viewer*" }, opacity = "0.94 0.88" })
hl.window_rule({ name = "opacity-wallpaper",      match = { tag = "wallpaper*" }, opacity = "0.94 0.88" })
hl.window_rule({ name = "opacity-editors",        match = { class = "^(gedit|org.gnome.TextEditor|mousepad)$" }, opacity = "0.92 0.86" })
hl.window_rule({ name = "opacity-deluge",         match = { class = "^(deluge)$" }, opacity = "0.95 0.90" })
hl.window_rule({ name = "opacity-seahorse",       match = { class = "^(seahorse)$" }, opacity = "0.94 0.88" })
hl.window_rule({ name = "opacity-pip",            match = { title = "^(Picture-in-Picture)$" }, opacity = "0.98 0.85" })

---------------------------------
---- SIZE, PIN, EXTRAS ----
---------------------------------

hl.window_rule({ name = "size-kool-cheat", match = { tag = "KooL_Cheat*" }, size = "monitor_w*0.65 monitor_h*0.90" })
hl.window_rule({ name = "size-wallpaper",  match = { tag = "wallpaper*" }, size = "monitor_w*0.70 monitor_h*0.70" })
hl.window_rule({ name = "size-settings",   match = { tag = "settings*" }, size = "monitor_w*0.70 monitor_h*0.70" })
hl.window_rule({ name = "size-whatsapp",   match = { class = "^([Ww]hatsapp-for-linux|ZapZap|com.rtosta.zapzap)$" }, size = "monitor_w*0.60 monitor_h*0.70" })
hl.window_rule({ name = "size-ferdium",    match = { class = "^([Ff]erdium)$" }, size = "monitor_w*0.60 monitor_h*0.70" })

hl.window_rule({ name = "pip-pin-aspect",  match = { title = "^(Picture-in-Picture)$" }, pin = true, keep_aspect_ratio = true })

hl.window_rule({ name = "games-noblur-fs", match = { tag = "games*" }, no_blur = true, fullscreen = true })

-- Prevent IntelliJ/JetBrains hover popups from stealing focus
hl.window_rule({ name = "noinitialfocus-jetbrains", match = { class = "^(jetbrains-.*)" }, no_initial_focus = true })
hl.window_rule({ name = "noinitialfocus-wind",      match = { title = "^(wind.*)$" }, no_initial_focus = true })

-- Hide Chrome/Chromium screen-sharing indicator bar
hl.window_rule({
    name             = "hide-chrome-share-bar",
    match            = { title = "^(.* is sharing (your screen|a window|a tab|a Chrome tab|your audio)\\.?)$" },
    workspace        = "special:silent silent",
    float            = true,
    no_initial_focus = true,
    border_size      = 0,
})

---------------------------------
---- CUSTOM GTK4 POPUPS ----
---------------------------------

hl.window_rule({
    name        = "gtk4-waybar-popups",
    match       = { class = "^(org\\.hypr\\.popup\\..*)$" },
    float       = true,
    pin         = true,
    border_size = 0,
    rounding    = 16,
    animation   = "popin 92%",
    move        = "monitor_w-window_w-12 42",
})
hl.window_rule({ name = "gtk4-popup-wifi",      match = { class = "^(org\\.hypr\\.popup\\.wifi)$" },      size = "360 470" })
hl.window_rule({ name = "gtk4-popup-bluetooth", match = { class = "^(org\\.hypr\\.popup\\.bluetooth)$" }, size = "360 470" })
hl.window_rule({ name = "gtk4-popup-audio",     match = { class = "^(org\\.hypr\\.popup\\.audio)$" },     size = "380 480" })

-- Custom GTK4 Screen-Share Picker (xdg-desktop-portal-hyprland)
hl.window_rule({
    name        = "gtk4-share-picker",
    match       = { class = "^(org\\.hypr\\.sharepicker)$" },
    float       = true,
    pin         = true,
    center      = true,
    border_size = 0,
    rounding    = 16,
    size        = "520 470",
    animation   = "popin 92%",
})

---------------------------------
---- LAYER RULES ----
---------------------------------

hl.layer_rule({ name = "layer-waybar",        match = { namespace = "^waybar$" },                     blur = true, ignore_alpha = 0.2 })
hl.layer_rule({ name = "layer-rofi",          match = { namespace = "^rofi$" },                       blur = true, ignore_alpha = 0.2, animation = "popin 90%" })
hl.layer_rule({ name = "layer-logout-dialog", match = { namespace = "^logout_dialog$" },              blur = true, ignore_alpha = 0,   animation = "fade" })
hl.layer_rule({ name = "layer-hypr-osd",      match = { namespace = "^hypr-osd$" },                   blur = true, ignore_alpha = 0.2, animation = "popin 90%" })
hl.layer_rule({ name = "layer-notifications", match = { namespace = "^notifications$" },              blur = true, ignore_alpha = 0 })
hl.layer_rule({ name = "layer-swaync-cc",     match = { namespace = "^swaync-control-center$" },      blur = true, ignore_alpha = 0.5, animation = "slide right" })
hl.layer_rule({ name = "layer-swaync-notif",  match = { namespace = "^swaync-notification-window$" }, blur = true, ignore_alpha = 0.5, animation = "slide right" })
hl.layer_rule({ name = "layer-qs-overview",   match = { namespace = "^quickshell:overview$" },        blur = true, ignore_alpha = 0.5 })
hl.layer_rule({ name = "layer-hyprlock-blur", match = { namespace = "^hyprlock-blur$" },              blur = true, ignore_alpha = 0,   animation = "fade" })
