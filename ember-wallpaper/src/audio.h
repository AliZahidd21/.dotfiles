#ifndef EMBER_AUDIO_H
#define EMBER_AUDIO_H

#include "config.h"
#include <stdbool.h>

typedef struct AudioEngine AudioEngine;

AudioEngine *audio_start(const char *device, bool demo_mode);
void audio_get_signals(AudioEngine *eng, float dt, AudioSignals *out);
void audio_stop(AudioEngine *eng);

#endif
