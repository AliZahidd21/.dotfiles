#ifndef EMBER_RENDERER_H
#define EMBER_RENDERER_H

#include "config.h"
#include <stdbool.h>

typedef struct Renderer Renderer;

Renderer *renderer_create(int width, int height, int num_particles);
void renderer_resize(Renderer *r, int width, int height);
void renderer_step_and_draw(Renderer *r, const SwarmParams *params, const AudioSignals *sig, float dt);
bool renderer_save_ppm(Renderer *r, const char *path);
void renderer_destroy(Renderer *r);

#endif
