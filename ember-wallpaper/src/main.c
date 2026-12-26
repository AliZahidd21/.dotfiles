#include "audio.h"
#include "config.h"
#include "renderer.h"

#include "wlr-layer-shell-unstable-v1-client-protocol.h"
#include "xdg-shell-client-protocol.h"

#include <EGL/egl.h>
#include <GL/gl.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include <wayland-egl.h>

static volatile sig_atomic_t g_running = 1;

static void on_signal(int sig) {
    (void)sig;
    g_running = 0;
}

static double now_sec(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

typedef struct {
    struct wl_display *display;
    struct wl_registry *registry;
    struct wl_compositor *compositor;
    struct zwlr_layer_shell_v1 *layer_shell;
    struct xdg_wm_base *xdg_wm_base;
    struct wl_output *target_output;
    char target_output_name[64];

    struct wl_surface *surface;
    struct zwlr_layer_surface_v1 *layer_surface;
    struct xdg_surface *xdg_surface;
    struct xdg_toplevel *xdg_toplevel;
    struct wl_egl_window *egl_window;

    EGLDisplay egl_dpy;
    EGLConfig egl_cfg;
    EGLContext egl_ctx;
    EGLSurface egl_surf;

    int width;
    int height;
    bool configured;
    bool preview_mode;
    Renderer *renderer;
} AppState;

/* ---- Output listener (for optional --output selection) ---- */
static void output_geometry(void *d, struct wl_output *o, int32_t x, int32_t y,
                            int32_t pw, int32_t ph, int32_t sp, const char *make,
                            const char *model, int32_t tr) {
    (void)d; (void)o; (void)x; (void)y; (void)pw; (void)ph;
    (void)sp; (void)make; (void)model; (void)tr;
}
static void output_mode(void *d, struct wl_output *o, uint32_t flags,
                        int32_t w, int32_t h, int32_t refresh) {
    (void)d; (void)o; (void)flags; (void)w; (void)h; (void)refresh;
}
static void output_done(void *d, struct wl_output *o) { (void)d; (void)o; }
static void output_scale(void *d, struct wl_output *o, int32_t factor) { (void)d; (void)o; (void)factor; }
static void output_name(void *d, struct wl_output *o, const char *name) {
    AppState *app = d;
    if (app->target_output_name[0] && strcmp(name, app->target_output_name) == 0) {
        app->target_output = o;
    }
}
static void output_description(void *d, struct wl_output *o, const char *desc) { (void)d; (void)o; (void)desc; }

static const struct wl_output_listener output_listener = {
    .geometry = output_geometry,
    .mode = output_mode,
    .done = output_done,
    .scale = output_scale,
    .name = output_name,
    .description = output_description,
};

/* ---- Registry listener ---- */
static void xdg_wm_base_ping(void *data, struct xdg_wm_base *base, uint32_t serial) {
    (void)data;
    xdg_wm_base_pong(base, serial);
}
static const struct xdg_wm_base_listener xdg_wm_base_listener = { .ping = xdg_wm_base_ping };

static void registry_global(void *data, struct wl_registry *reg, uint32_t name,
                            const char *interface, uint32_t version) {
    AppState *app = data;
    if (strcmp(interface, wl_compositor_interface.name) == 0) {
        app->compositor = wl_registry_bind(reg, name, &wl_compositor_interface, 4);
    } else if (strcmp(interface, zwlr_layer_shell_v1_interface.name) == 0) {
        uint32_t v = version < 4 ? version : 4;
        app->layer_shell = wl_registry_bind(reg, name, &zwlr_layer_shell_v1_interface, v);
    } else if (strcmp(interface, xdg_wm_base_interface.name) == 0) {
        app->xdg_wm_base = wl_registry_bind(reg, name, &xdg_wm_base_interface, 1);
        xdg_wm_base_add_listener(app->xdg_wm_base, &xdg_wm_base_listener, app);
    } else if (strcmp(interface, wl_output_interface.name) == 0 && version >= 4) {
        struct wl_output *out = wl_registry_bind(reg, name, &wl_output_interface, 4);
        wl_output_add_listener(out, &output_listener, app);
    }
}
static void registry_remove(void *data, struct wl_registry *reg, uint32_t name) {
    (void)data; (void)reg; (void)name;
}
static const struct wl_registry_listener registry_listener = {
    .global = registry_global,
    .global_remove = registry_remove,
};

/* ---- Layer surface listener ---- */
static void layer_configure(void *data, struct zwlr_layer_surface_v1 *surf,
                            uint32_t serial, uint32_t width, uint32_t height) {
    AppState *app = data;
    zwlr_layer_surface_v1_ack_configure(surf, serial);
    if (width > 0 && height > 0) {
        app->width = (int)width;
        app->height = (int)height;
        if (app->egl_window) wl_egl_window_resize(app->egl_window, app->width, app->height, 0, 0);
        if (app->renderer) renderer_resize(app->renderer, app->width, app->height);
    }
    app->configured = true;
}
static void layer_closed(void *data, struct zwlr_layer_surface_v1 *surf) {
    (void)data; (void)surf;
    g_running = 0;
}
static const struct zwlr_layer_surface_v1_listener layer_surface_listener = {
    .configure = layer_configure,
    .closed = layer_closed,
};

/* ---- XDG surface listener (for --preview mode) ---- */
static void xdg_surface_configure(void *data, struct xdg_surface *surf, uint32_t serial) {
    AppState *app = data;
    xdg_surface_ack_configure(surf, serial);
    app->configured = true;
}
static const struct xdg_surface_listener xdg_surface_listener = {
    .configure = xdg_surface_configure,
};

static void xdg_toplevel_configure(void *data, struct xdg_toplevel *tl,
                                   int32_t w, int32_t h, struct wl_array *states) {
    (void)tl; (void)states;
    AppState *app = data;
    if (w > 0 && h > 0) {
        app->width = w;
        app->height = h;
        if (app->egl_window) wl_egl_window_resize(app->egl_window, w, h, 0, 0);
        if (app->renderer) renderer_resize(app->renderer, w, h);
    }
}
static void xdg_toplevel_close(void *data, struct xdg_toplevel *tl) {
    (void)data; (void)tl;
    g_running = 0;
}
static const struct xdg_toplevel_listener xdg_toplevel_listener = {
    .configure = xdg_toplevel_configure,
    .close = xdg_toplevel_close,
};

static bool init_egl(AppState *app) {
    app->egl_dpy = eglGetDisplay((EGLNativeDisplayType)app->display);
    if (app->egl_dpy == EGL_NO_DISPLAY) return false;
    if (!eglInitialize(app->egl_dpy, NULL, NULL)) return false;
    if (!eglBindAPI(EGL_OPENGL_API)) return false;

    const EGLint cfg_attribs[] = {
        EGL_SURFACE_TYPE, EGL_WINDOW_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENGL_BIT,
        EGL_RED_SIZE, 8,
        EGL_GREEN_SIZE, 8,
        EGL_BLUE_SIZE, 8,
        EGL_NONE
    };
    EGLint n = 0;
    if (!eglChooseConfig(app->egl_dpy, cfg_attribs, &app->egl_cfg, 1, &n) || n < 1) {
        return false;
    }

    const EGLint ctx_attribs[] = {
        EGL_CONTEXT_MAJOR_VERSION, 4,
        EGL_CONTEXT_MINOR_VERSION, 3,
        EGL_CONTEXT_OPENGL_PROFILE_MASK, EGL_CONTEXT_OPENGL_CORE_PROFILE_BIT,
        EGL_NONE
    };
    app->egl_ctx = eglCreateContext(app->egl_dpy, app->egl_cfg, EGL_NO_CONTEXT, ctx_attribs);
    if (app->egl_ctx == EGL_NO_CONTEXT) return false;

    app->egl_window = wl_egl_window_create(app->surface, app->width, app->height);
    app->egl_surf = eglCreateWindowSurface(app->egl_dpy, app->egl_cfg,
                                           (EGLNativeWindowType)app->egl_window, NULL);
    if (app->egl_surf == EGL_NO_SURFACE) return false;

    if (!eglMakeCurrent(app->egl_dpy, app->egl_surf, app->egl_surf, app->egl_ctx)) return false;
    eglSwapInterval(app->egl_dpy, 0); /* We pace frames cleanly with clock_nanosleep */
    return true;
}

static void print_usage(const char *prog) {
    printf("Usage: %s [options]\n"
           "  --config <path>     SoundViz JSON preset file (hot-reloads on edit)\n"
           "  --particles <N>     Particle count (default: 98304)\n"
           "  --fps <N>           Target frame rate (default: 60, try 30 for battery)\n"
           "  --output <name>     Target Wayland output (e.g. eDP-1)\n"
           "  --device <name>     PulseAudio monitor device (default: @DEFAULT_MONITOR@)\n"
           "  --demo              Use synthetic 124 BPM beat instead of live audio\n"
           "  --preview           Run in a normal floating window instead of wallpaper\n"
           "  --screenshot <ppm>  Render ~90 frames, save PPM screenshot, and exit\n",
           prog);
}

int main(int argc, char **argv) {
    const char *config_path = "/home/alii/ember-wallpaper/preset.json";
    const char *audio_device = NULL;
    const char *screenshot_path = NULL;
    int num_particles = 131072;
    int target_fps = 60;
    bool demo_mode = false;
    bool preview_mode = false;

    AppState app;
    memset(&app, 0, sizeof(app));
    app.width = 1920;
    app.height = 1080;

    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "--config") == 0 && i + 1 < argc) {
            config_path = argv[++i];
        } else if (strcmp(argv[i], "--particles") == 0 && i + 1 < argc) {
            num_particles = atoi(argv[++i]);
            if (num_particles < 1024) num_particles = 1024;
            if (num_particles > 524288) num_particles = 524288;
        } else if (strcmp(argv[i], "--fps") == 0 && i + 1 < argc) {
            target_fps = atoi(argv[++i]);
            if (target_fps < 10) target_fps = 10;
            if (target_fps > 144) target_fps = 144;
        } else if (strcmp(argv[i], "--output") == 0 && i + 1 < argc) {
            snprintf(app.target_output_name, sizeof(app.target_output_name), "%s", argv[++i]);
        } else if (strcmp(argv[i], "--device") == 0 && i + 1 < argc) {
            audio_device = argv[++i];
        } else if (strcmp(argv[i], "--demo") == 0) {
            demo_mode = true;
        } else if (strcmp(argv[i], "--preview") == 0) {
            preview_mode = true;
            app.width = 1280;
            app.height = 720;
        } else if (strcmp(argv[i], "--screenshot") == 0 && i + 1 < argc) {
            screenshot_path = argv[++i];
        } else if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {
            print_usage(argv[0]);
            return 0;
        }
    }
    app.preview_mode = preview_mode;

    signal(SIGINT, on_signal);
    signal(SIGTERM, on_signal);

    PresetConfig cfg;
    config_set_defaults(&cfg);
    if (config_path) config_load(&cfg, config_path);

    app.display = wl_display_connect(NULL);
    if (!app.display) {
        fprintf(stderr, "[wayland] Failed to connect to Wayland display\n");
        return 1;
    }

    app.registry = wl_display_get_registry(app.display);
    wl_registry_add_listener(app.registry, &registry_listener, &app);
    wl_display_roundtrip(app.display);
    wl_display_roundtrip(app.display); /* receive output names */

    if (!app.compositor) {
        fprintf(stderr, "[wayland] Missing wl_compositor\n");
        return 1;
    }

    app.surface = wl_compositor_create_surface(app.compositor);

    if (preview_mode) {
        if (!app.xdg_wm_base) {
            fprintf(stderr, "[wayland] Missing xdg_wm_base\n");
            return 1;
        }
        app.xdg_surface = xdg_wm_base_get_xdg_surface(app.xdg_wm_base, app.surface);
        xdg_surface_add_listener(app.xdg_surface, &xdg_surface_listener, &app);
        app.xdg_toplevel = xdg_surface_get_toplevel(app.xdg_surface);
        xdg_toplevel_add_listener(app.xdg_toplevel, &xdg_toplevel_listener, &app);
        xdg_toplevel_set_title(app.xdg_toplevel, "Ember Live Wallpaper Preview");
        wl_surface_commit(app.surface);
    } else {
        if (!app.layer_shell) {
            fprintf(stderr, "[wayland] Compositor does not support zwlr_layer_shell_v1\n");
            return 1;
        }
        app.layer_surface = zwlr_layer_shell_v1_get_layer_surface(
            app.layer_shell, app.surface, app.target_output,
            ZWLR_LAYER_SHELL_V1_LAYER_BACKGROUND, "ember-wallpaper");
        zwlr_layer_surface_v1_set_size(app.layer_surface, 0, 0);
        zwlr_layer_surface_v1_set_anchor(app.layer_surface,
            ZWLR_LAYER_SURFACE_V1_ANCHOR_TOP |
            ZWLR_LAYER_SURFACE_V1_ANCHOR_BOTTOM |
            ZWLR_LAYER_SURFACE_V1_ANCHOR_LEFT |
            ZWLR_LAYER_SURFACE_V1_ANCHOR_RIGHT);
        zwlr_layer_surface_v1_set_exclusive_zone(app.layer_surface, -1);
        zwlr_layer_surface_v1_set_keyboard_interactivity(
            app.layer_surface, ZWLR_LAYER_SURFACE_V1_KEYBOARD_INTERACTIVITY_NONE);
        zwlr_layer_surface_v1_add_listener(app.layer_surface, &layer_surface_listener, &app);

        /* Make background surface fully click-through */
        struct wl_region *empty = wl_compositor_create_region(app.compositor);
        wl_surface_set_input_region(app.surface, empty);
        wl_region_destroy(empty);

        wl_surface_commit(app.surface);
    }

    while (!app.configured && g_running) {
        if (wl_display_dispatch(app.display) < 0) break;
    }

    if (!init_egl(&app)) {
        fprintf(stderr, "[egl] Failed to initialize OpenGL 4.3 Core EGL context\n");
        return 1;
    }

    app.renderer = renderer_create(app.width, app.height, num_particles);
    if (!app.renderer) {
        fprintf(stderr, "[renderer] Failed to initialize shaders\n");
        return 1;
    }

    AudioEngine *audio = audio_start(audio_device, demo_mode);

    double last_time = now_sec();
    double last_reload = last_time;
    const double frame_budget = 1.0 / (double)target_fps;
    int frame_count = 0;

    while (g_running) {
        wl_display_dispatch_pending(app.display);
        if (wl_display_flush(app.display) < 0) break;

        double t0 = now_sec();
        float dt = (float)(t0 - last_time);
        last_time = t0;

        if (t0 - last_reload > 0.04) {
            config_check_reload(&cfg);
            last_reload = t0;
        }

        AudioSignals sig;
        audio_get_signals(audio, dt, &sig);

        SwarmParams params;
        config_evaluate(&cfg, &sig, dt, &params);

        renderer_step_and_draw(app.renderer, &params, &sig, dt);

        if (screenshot_path && frame_count == 110) {
            renderer_save_ppm(app.renderer, screenshot_path);
            fprintf(stderr, "[screenshot] Saved %s\n", screenshot_path);
            g_running = 0;
        }

        eglSwapBuffers(app.egl_dpy, app.egl_surf);
        frame_count++;

        /* Frame pacing */
        double elapsed = now_sec() - t0;
        if (elapsed < frame_budget) {
            double rem = frame_budget - elapsed;
            struct timespec req = {
                .tv_sec = (time_t)rem,
                .tv_nsec = (long)((rem - (time_t)rem) * 1e9)
            };
            nanosleep(&req, NULL);
        }
    }

    audio_stop(audio);
    renderer_destroy(app.renderer);
    eglDestroySurface(app.egl_dpy, app.egl_surf);
    eglDestroyContext(app.egl_dpy, app.egl_ctx);
    eglTerminate(app.egl_dpy);
    wl_egl_window_destroy(app.egl_window);
    if (app.layer_surface) zwlr_layer_surface_v1_destroy(app.layer_surface);
    if (app.xdg_toplevel) xdg_toplevel_destroy(app.xdg_toplevel);
    if (app.xdg_surface) xdg_surface_destroy(app.xdg_surface);
    wl_surface_destroy(app.surface);
    wl_display_disconnect(app.display);
    return 0;
}
