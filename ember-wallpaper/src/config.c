#include "config.h"

#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

static void hex_to_rgb(const char *hex, float out[3]) {
    if (!hex) return;
    if (hex[0] == '#') hex++;
    if (strlen(hex) < 6) return;
    unsigned int val = 0;
    if (sscanf(hex, "%6x", &val) == 1) {
        float r = ((val >> 16) & 0xFF) / 255.0f;
        float g = ((val >> 8) & 0xFF) / 255.0f;
        float b = (val & 0xFF) / 255.0f;
        /* Convert sRGB to linear for HDR shading */
        out[0] = powf(r, 2.2f);
        out[1] = powf(g, 2.2f);
        out[2] = powf(b, 2.2f);
    }
}

void config_set_defaults(PresetConfig *cfg) {
    memset(cfg, 0, sizeof(*cfg));
    snprintf(cfg->name, sizeof(cfg->name), "Ember");
    hex_to_rgb("#ff2d1a", cfg->base.colorA);
    hex_to_rgb("#ff9a1f", cfg->base.colorB);
    hex_to_rgb("#fff0b0", cfg->base.colorC);

    cfg->base.shellRadius = 4.0f;
    cfg->base.shellSpread = 3.0f;
    cfg->base.spring = 2.0f;
    cfg->base.damping = 2.0f;

    cfg->base.swirl = 3.0f;
    cfg->base.turbulence = 4.5f;
    cfg->base.noiseScale = 0.65f;
    cfg->base.flowSpeed = 0.5f;
    cfg->base.impulse = 6.0f;

    cfg->base.particleSize = 0.040f;
    cfg->base.glow = 0.24f;
    cfg->base.colorShift = 0.0f;

    cfg->base.bloomStrength = 1.6f;
    cfg->base.bloomThreshold = 0.55f;

    cfg->base.camDistance = 18.0f;
    cfg->base.camHeight = 2.2f;
    cfg->base.orbitSpeed = 0.060f;
    cfg->base.centerY = -0.6f;
    cfg->base.verticalBias = 0.48f;
}

static SignalId parse_signal(const char *s) {
    if (strcmp(s, "drive.low") == 0) return SIG_DRIVE_LOW;
    if (strcmp(s, "drive.mid") == 0) return SIG_DRIVE_MID;
    if (strcmp(s, "drive.high") == 0) return SIG_DRIVE_HIGH;
    if (strcmp(s, "drive.pulse") == 0) return SIG_DRIVE_PULSE;
    if (strcmp(s, "mood.energy") == 0) return SIG_MOOD_ENERGY;
    if (strcmp(s, "mood.brightness") == 0) return SIG_MOOD_BRIGHTNESS;
    if (strcmp(s, "mood.noisiness") == 0) return SIG_MOOD_NOISINESS;
    return SIG_NONE;
}

static ParamId parse_param(const char *s) {
    if (strcmp(s, "shellRadius") == 0) return PARAM_SHELL_RADIUS;
    if (strcmp(s, "shellSpread") == 0) return PARAM_SHELL_SPREAD;
    if (strcmp(s, "spring") == 0) return PARAM_SPRING;
    if (strcmp(s, "damping") == 0) return PARAM_DAMPING;
    if (strcmp(s, "swirl") == 0) return PARAM_SWIRL;
    if (strcmp(s, "turbulence") == 0) return PARAM_TURBULENCE;
    if (strcmp(s, "noiseScale") == 0) return PARAM_NOISE_SCALE;
    if (strcmp(s, "flowSpeed") == 0) return PARAM_FLOW_SPEED;
    if (strcmp(s, "impulse") == 0) return PARAM_IMPULSE;
    if (strcmp(s, "glow") == 0) return PARAM_GLOW;
    if (strcmp(s, "colorShift") == 0) return PARAM_COLOR_SHIFT;
    if (strcmp(s, "bloomStrength") == 0) return PARAM_BLOOM_STRENGTH;
    if (strcmp(s, "bloomThreshold") == 0) return PARAM_BLOOM_THRESHOLD;
    if (strcmp(s, "particleSize") == 0) return PARAM_PARTICLE_SIZE;
    if (strcmp(s, "camDistance") == 0) return PARAM_CAM_DISTANCE;
    if (strcmp(s, "camHeight") == 0) return PARAM_CAM_HEIGHT;
    if (strcmp(s, "orbitSpeed") == 0) return PARAM_ORBIT_SPEED;
    if (strcmp(s, "centerY") == 0) return PARAM_CENTER_Y;
    if (strcmp(s, "verticalBias") == 0) return PARAM_VERTICAL_BIAS;
    return PARAM_NONE;
}

/* Minimal recursive-descent JSON reader tailored for preset files */
typedef struct {
    const char *p;
} JsonCursor;

static void skip_ws(JsonCursor *c) {
    while (*c->p && isspace((unsigned char)*c->p)) c->p++;
}

static bool parse_string(JsonCursor *c, char *buf, size_t max_len) {
    skip_ws(c);
    if (*c->p != '"') return false;
    c->p++;
    size_t i = 0;
    while (*c->p && *c->p != '"') {
        char ch = *c->p++;
        if (ch == '\\' && *c->p) {
            ch = *c->p++;
        }
        if (i + 1 < max_len) buf[i++] = ch;
    }
    if (*c->p != '"') return false;
    c->p++;
    if (max_len > 0) buf[i] = '\0';
    return true;
}

static bool parse_number(JsonCursor *c, float *out) {
    skip_ws(c);
    char *end = NULL;
    float v = strtof(c->p, &end);
    if (end == c->p) return false;
    c->p = end;
    *out = v;
    return true;
}

static void skip_value(JsonCursor *c);

static void skip_object(JsonCursor *c) {
    skip_ws(c);
    if (*c->p != '{') return;
    c->p++;
    while (*c->p) {
        skip_ws(c);
        if (*c->p == '}') { c->p++; return; }
        char key[64];
        if (!parse_string(c, key, sizeof(key))) return;
        skip_ws(c);
        if (*c->p == ':') c->p++;
        skip_value(c);
        skip_ws(c);
        if (*c->p == ',') c->p++;
    }
}

static void skip_array(JsonCursor *c) {
    skip_ws(c);
    if (*c->p != '[') return;
    c->p++;
    while (*c->p) {
        skip_ws(c);
        if (*c->p == ']') { c->p++; return; }
        skip_value(c);
        skip_ws(c);
        if (*c->p == ',') c->p++;
    }
}

static void skip_value(JsonCursor *c) {
    skip_ws(c);
    if (*c->p == '{') { skip_object(c); return; }
    if (*c->p == '[') { skip_array(c); return; }
    if (*c->p == '"') {
        char tmp[8];
        parse_string(c, tmp, sizeof(tmp));
        return;
    }
    while (*c->p && *c->p != ',' && *c->p != '}' && *c->p != ']' && !isspace((unsigned char)*c->p)) {
        c->p++;
    }
}

static void parse_params_object(JsonCursor *c, SwarmParams *p) {
    skip_ws(c);
    if (*c->p != '{') { skip_value(c); return; }
    c->p++;
    while (*c->p) {
        skip_ws(c);
        if (*c->p == '}') { c->p++; return; }
        char key[64];
        if (!parse_string(c, key, sizeof(key))) return;
        skip_ws(c);
        if (*c->p == ':') c->p++;
        skip_ws(c);

        if (strcmp(key, "colorA") == 0 || strcmp(key, "colorB") == 0 || strcmp(key, "colorC") == 0) {
            char hex[32];
            if (parse_string(c, hex, sizeof(hex))) {
                if (strcmp(key, "colorA") == 0) hex_to_rgb(hex, p->colorA);
                else if (strcmp(key, "colorB") == 0) hex_to_rgb(hex, p->colorB);
                else hex_to_rgb(hex, p->colorC);
            } else {
                skip_value(c);
            }
        } else {
            float v = 0.0f;
            if (parse_number(c, &v)) {
                if (strcmp(key, "shellRadius") == 0) p->shellRadius = v;
                else if (strcmp(key, "shellSpread") == 0) p->shellSpread = v;
                else if (strcmp(key, "spring") == 0) p->spring = v;
                else if (strcmp(key, "damping") == 0) p->damping = v;
                else if (strcmp(key, "swirl") == 0) p->swirl = v;
                else if (strcmp(key, "turbulence") == 0) p->turbulence = v;
                else if (strcmp(key, "noiseScale") == 0) p->noiseScale = v;
                else if (strcmp(key, "flowSpeed") == 0) p->flowSpeed = v;
                else if (strcmp(key, "impulse") == 0) p->impulse = v;
                else if (strcmp(key, "particleSize") == 0) p->particleSize = v;
                else if (strcmp(key, "glow") == 0) p->glow = v;
                else if (strcmp(key, "colorShift") == 0) p->colorShift = v;
                else if (strcmp(key, "bloomStrength") == 0) p->bloomStrength = v;
                else if (strcmp(key, "bloomThreshold") == 0) p->bloomThreshold = v;
                else if (strcmp(key, "camDistance") == 0) p->camDistance = v;
                else if (strcmp(key, "camHeight") == 0) p->camHeight = v;
                else if (strcmp(key, "orbitSpeed") == 0) p->orbitSpeed = v;
                else if (strcmp(key, "centerY") == 0) p->centerY = v;
                else if (strcmp(key, "verticalBias") == 0) p->verticalBias = v;
            } else {
                skip_value(c);
            }
        }

        skip_ws(c);
        if (*c->p == ',') c->p++;
    }
}

static void parse_bindings_array(JsonCursor *c, PresetConfig *cfg) {
    skip_ws(c);
    if (*c->p != '[') { skip_value(c); return; }
    c->p++;
    cfg->binding_count = 0;

    while (*c->p) {
        skip_ws(c);
        if (*c->p == ']') { c->p++; return; }
        if (*c->p != '{') { skip_value(c); }
        else {
            c->p++;
            AudioBinding b;
            memset(&b, 0, sizeof(b));
            b.release = 0.08f;

            while (*c->p) {
                skip_ws(c);
                if (*c->p == '}') { c->p++; break; }
                char key[64];
                if (!parse_string(c, key, sizeof(key))) break;
                skip_ws(c);
                if (*c->p == ':') c->p++;
                skip_ws(c);

                if (strcmp(key, "from") == 0) {
                    char val[64];
                    if (parse_string(c, val, sizeof(val))) b.from = parse_signal(val);
                    else skip_value(c);
                } else if (strcmp(key, "to") == 0) {
                    char val[64];
                    if (parse_string(c, val, sizeof(val))) b.to = parse_param(val);
                    else skip_value(c);
                } else if (strcmp(key, "gain") == 0) {
                    float v = 0.0f;
                    if (parse_number(c, &v)) b.gain = v;
                    else skip_value(c);
                } else if (strcmp(key, "release") == 0) {
                    float v = 0.08f;
                    if (parse_number(c, &v)) b.release = v;
                    else skip_value(c);
                } else {
                    skip_value(c);
                }

                skip_ws(c);
                if (*c->p == ',') c->p++;
            }

            if (b.from != SIG_NONE && b.to != PARAM_NONE && cfg->binding_count < MAX_BINDINGS) {
                cfg->bindings[cfg->binding_count++] = b;
            }
        }
        skip_ws(c);
        if (*c->p == ',') c->p++;
    }
}

bool config_load(PresetConfig *cfg, const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) {
        fprintf(stderr, "[config] Cannot open %s\n", path);
        return false;
    }
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (sz <= 0 || sz > 1024 * 1024) {
        fclose(f);
        return false;
    }
    char *buf = malloc((size_t)sz + 1);
    if (!buf) {
        fclose(f);
        return false;
    }
    if (fread(buf, 1, (size_t)sz, f) != (size_t)sz) {
        free(buf);
        fclose(f);
        return false;
    }
    buf[sz] = '\0';
    fclose(f);

    PresetConfig tmp;
    config_set_defaults(&tmp);
    snprintf(tmp.path, sizeof(tmp.path), "%s", path);

    struct stat st;
    if (stat(path, &st) == 0) tmp.mtim = st.st_mtim;

    JsonCursor c = { buf };
    skip_ws(&c);
    if (*c.p == '{') {
        c.p++;
        while (*c.p) {
            skip_ws(&c);
            if (*c.p == '}') break;
            char key[64];
            if (!parse_string(&c, key, sizeof(key))) break;
            skip_ws(&c);
            if (*c.p == ':') c.p++;
            skip_ws(&c);

            if (strcmp(key, "name") == 0) {
                parse_string(&c, tmp.name, sizeof(tmp.name));
            } else if (strcmp(key, "params") == 0) {
                parse_params_object(&c, &tmp.base);
            } else if (strcmp(key, "bindings") == 0) {
                parse_bindings_array(&c, &tmp);
            } else {
                skip_value(&c);
            }

            skip_ws(&c);
            if (*c.p == ',') c.p++;
        }
    }

    /* Preserve live audio binding envelopes on hot-reload for smooth slider dragging */
    for (int i = 0; i < tmp.binding_count; i++) {
        for (int j = 0; j < cfg->binding_count; j++) {
            if (tmp.bindings[i].from == cfg->bindings[j].from &&
                tmp.bindings[i].to == cfg->bindings[j].to) {
                tmp.bindings[i].env = cfg->bindings[j].env;
                break;
            }
        }
    }

    free(buf);
    *cfg = tmp;
    return true;
}

bool config_check_reload(PresetConfig *cfg) {
    if (!cfg->path[0]) return false;
    struct stat st;
    if (stat(cfg->path, &st) != 0) return false;
    if (st.st_mtim.tv_sec != cfg->mtim.tv_sec || st.st_mtim.tv_nsec != cfg->mtim.tv_nsec) {
        return config_load(cfg, cfg->path);
    }
    return false;
}

static void add_param(SwarmParams *p, ParamId id, float delta) {
    switch (id) {
        case PARAM_SHELL_RADIUS:    p->shellRadius += delta; break;
        case PARAM_SHELL_SPREAD:    p->shellSpread += delta; break;
        case PARAM_SPRING:          p->spring += delta; break;
        case PARAM_DAMPING:         p->damping += delta; break;
        case PARAM_SWIRL:           p->swirl += delta; break;
        case PARAM_TURBULENCE:      p->turbulence += delta; break;
        case PARAM_NOISE_SCALE:     p->noiseScale += delta; break;
        case PARAM_FLOW_SPEED:      p->flowSpeed += delta; break;
        case PARAM_IMPULSE:         p->impulse += delta; break;
        case PARAM_GLOW:            p->glow += delta; break;
        case PARAM_COLOR_SHIFT:     p->colorShift += delta; break;
        case PARAM_BLOOM_STRENGTH:  p->bloomStrength += delta; break;
        case PARAM_BLOOM_THRESHOLD: p->bloomThreshold += delta; break;
        case PARAM_PARTICLE_SIZE:   p->particleSize += delta; break;
        case PARAM_CAM_DISTANCE:    p->camDistance += delta; break;
        case PARAM_CAM_HEIGHT:      p->camHeight += delta; break;
        case PARAM_ORBIT_SPEED:     p->orbitSpeed += delta; break;
        case PARAM_CENTER_Y:        p->centerY += delta; break;
        case PARAM_VERTICAL_BIAS:   p->verticalBias += delta; break;
        default: break;
    }
}

void config_evaluate(PresetConfig *cfg, const AudioSignals *sig, float dt, SwarmParams *out) {
    *out = cfg->base;
    for (int i = 0; i < cfg->binding_count; i++) {
        AudioBinding *b = &cfg->bindings[i];
        float raw = sig->values[b->from];
        if (raw > b->env) {
            /* Snappy attack */
            float atk = 1.0f - expf(-dt / 0.015f);
            b->env += (raw - b->env) * atk;
        } else {
            float rel_t = b->release > 0.005f ? b->release : 0.05f;
            float rel = 1.0f - expf(-dt / rel_t);
            b->env += (raw - b->env) * rel;
        }
        add_param(out, b->to, b->env * b->gain);
    }

    /* Safety clamps */
    if (out->shellRadius < 0.5f) out->shellRadius = 0.5f;
    if (out->shellSpread < 0.05f) out->shellSpread = 0.05f;
    if (out->spring < 0.05f) out->spring = 0.05f;
    if (out->damping < 0.1f) out->damping = 0.1f;
    if (out->noiseScale < 0.05f) out->noiseScale = 0.05f;
    if (out->glow < 0.02f) out->glow = 0.02f;
    if (out->bloomStrength < 0.0f) out->bloomStrength = 0.0f;
    if (out->camDistance < 5.0f) out->camDistance = 5.0f;
}
