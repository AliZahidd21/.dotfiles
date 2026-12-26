#ifndef EMBER_CONFIG_H
#define EMBER_CONFIG_H

#include <stdbool.h>
#include <time.h>

#define MAX_BINDINGS 64

typedef enum {
    SIG_NONE = 0,
    SIG_DRIVE_LOW,
    SIG_DRIVE_MID,
    SIG_DRIVE_HIGH,
    SIG_DRIVE_PULSE,
    SIG_MOOD_ENERGY,
    SIG_MOOD_BRIGHTNESS,
    SIG_MOOD_NOISINESS,
    SIG_COUNT
} SignalId;

typedef enum {
    PARAM_NONE = 0,
    PARAM_SHELL_RADIUS,
    PARAM_SHELL_SPREAD,
    PARAM_SPRING,
    PARAM_DAMPING,
    PARAM_SWIRL,
    PARAM_TURBULENCE,
    PARAM_NOISE_SCALE,
    PARAM_FLOW_SPEED,
    PARAM_IMPULSE,
    PARAM_GLOW,
    PARAM_COLOR_SHIFT,
    PARAM_BLOOM_STRENGTH,
    PARAM_BLOOM_THRESHOLD,
    PARAM_PARTICLE_SIZE,
    PARAM_CAM_DISTANCE,
    PARAM_CAM_HEIGHT,
    PARAM_ORBIT_SPEED,
    PARAM_CENTER_Y,
    PARAM_VERTICAL_BIAS
} ParamId;

typedef struct {
    float colorA[3];
    float colorB[3];
    float colorC[3];

    float shellRadius;
    float shellSpread;
    float spring;
    float damping;

    float swirl;
    float turbulence;
    float noiseScale;
    float flowSpeed;
    float impulse;

    float particleSize;
    float glow;
    float colorShift;

    float bloomStrength;
    float bloomThreshold;

    float camDistance;
    float camHeight;
    float orbitSpeed;
    float centerY;
    float verticalBias;
} SwarmParams;

typedef struct {
    SignalId from;
    ParamId to;
    float gain;
    float release;
    float env;
} AudioBinding;

typedef struct {
    char path[512];
    char name[128];
    struct timespec mtim;
    SwarmParams base;
    AudioBinding bindings[MAX_BINDINGS];
    int binding_count;
} PresetConfig;

typedef struct {
    float values[SIG_COUNT];
} AudioSignals;

void config_set_defaults(PresetConfig *cfg);
bool config_load(PresetConfig *cfg, const char *path);
bool config_check_reload(PresetConfig *cfg);
void config_evaluate(PresetConfig *cfg, const AudioSignals *sig, float dt, SwarmParams *out);

#endif
