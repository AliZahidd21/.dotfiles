#include "audio.h"

#include <fftw3.h>
#include <math.h>
#include <pthread.h>
#include <pulse/pulseaudio.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define SAMPLE_RATE 48000
#define FFT_SIZE    2048
#define FFT_BINS    (FFT_SIZE / 2 + 1)
#define HOP_SIZE    512

struct AudioEngine {
    bool demo_mode;
    double demo_time;

    char device[256];
    pthread_t thread;
    pthread_mutex_t lock;
    volatile bool running;

    /* Ring buffer & FFT state (audio thread only) */
    float ring[FFT_SIZE];
    int ring_pos;
    int samples_since_hop;
    float hann[FFT_SIZE];
    float *fft_in;
    fftwf_complex *fft_out;
    fftwf_plan fft_plan;
    float prev_mag[FFT_BINS];

    /* Adaptive trackers */
    float flux_avg;
    float peak_low;
    float peak_mid;
    float peak_high;
    float pulse_env;
    float pulse_cooldown;

    /* Thread-shared analyzed signals */
    AudioSignals current;
};

static float clampf(float x, float lo, float hi) {
    return x < lo ? lo : (x > hi ? hi : x);
}

static void analyze_frame(AudioEngine *eng) {
    /* Copy circular buffer into FFT input with Hann window + compute RMS */
    double sum_sq = 0.0;
    for (int i = 0; i < FFT_SIZE; i++) {
        float s = eng->ring[(eng->ring_pos + i) & (FFT_SIZE - 1)];
        sum_sq += (double)s * (double)s;
        eng->fft_in[i] = s * eng->hann[i];
    }
    float rms = sqrtf((float)(sum_sq / FFT_SIZE));

    fftwf_execute(eng->fft_plan);

    const float bin_hz = (float)SAMPLE_RATE / (float)FFT_SIZE;
    const float inv_n = 1.0f / (float)(FFT_SIZE * 0.5f);

    double low_sum = 0.0, mid_sum = 0.0, high_sum = 0.0;
    int low_n = 0, mid_n = 0, high_n = 0;

    double flux = 0.0;
    double mag_sum = 0.0;
    double freq_weighted = 0.0;
    double log_mag_sum = 0.0;
    int flat_n = 0;

    for (int k = 1; k < FFT_BINS; k++) {
        float re = eng->fft_out[k][0] * inv_n;
        float im = eng->fft_out[k][1] * inv_n;
        float mag = sqrtf(re * re + im * im);
        float hz = k * bin_hz;

        float diff = mag - eng->prev_mag[k];
        eng->prev_mag[k] = mag;

        if (hz >= 25.0f && hz < 160.0f) {
            low_sum += mag * mag;
            low_n++;
            if (diff > 0.0f) flux += diff * 3.0; /* Kick/bass emphasis */
        } else if (hz >= 160.0f && hz < 2000.0f) {
            mid_sum += mag * mag;
            mid_n++;
            if (diff > 0.0f) flux += diff * 1.2;
        } else if (hz >= 2000.0f && hz <= 14000.0f) {
            high_sum += mag * mag;
            high_n++;
            if (diff > 0.0f) flux += diff * 0.4;
        }

        if (hz >= 40.0f && hz <= 12000.0f) {
            mag_sum += mag;
            freq_weighted += mag * hz;
            log_mag_sum += logf(mag + 1e-7f);
            flat_n++;
        }
    }

    float low_rms  = low_n  ? sqrtf((float)(low_sum  / low_n))  : 0.0f;
    float mid_rms  = mid_n  ? sqrtf((float)(mid_sum  / mid_n))  : 0.0f;
    float high_rms = high_n ? sqrtf((float)(high_sum / high_n)) : 0.0f;

    /* Soft AGC so quiet & loud tracks both feel alive, with a noise floor */
    const float dt = (float)HOP_SIZE / (float)SAMPLE_RATE;
    const float decay = expf(-dt / 4.0f);
    eng->peak_low  = fmaxf(low_rms,  fmaxf(0.015f, eng->peak_low  * decay));
    eng->peak_mid  = fmaxf(mid_rms,  fmaxf(0.008f, eng->peak_mid  * decay));
    eng->peak_high = fmaxf(high_rms, fmaxf(0.004f, eng->peak_high * decay));

    /* Gate near silence cleanly */
    float activity = clampf((rms - 0.0008f) / 0.006f, 0.0f, 1.0f);

    float low  = clampf(powf(low_rms  / (eng->peak_low  + 1e-6f), 0.85f), 0.0f, 1.0f) * activity;
    float mid  = clampf(powf(mid_rms  / (eng->peak_mid  + 1e-6f), 0.85f), 0.0f, 1.0f) * activity;
    float high = clampf(powf(high_rms / (eng->peak_high + 1e-6f), 0.85f), 0.0f, 1.0f) * activity;

    /* Onset / beat pulse detection */
    float flux_f = (float)flux;
    eng->flux_avg = eng->flux_avg * 0.94f + flux_f * 0.06f;
    eng->pulse_cooldown = fmaxf(0.0f, eng->pulse_cooldown - dt);
    eng->pulse_env *= expf(-dt / 0.11f);

    float thresh = fmaxf(0.015f, eng->flux_avg * 1.55f);
    if (activity > 0.25f && flux_f > thresh && eng->pulse_cooldown <= 0.0f) {
        float strength = clampf((flux_f - thresh) / (thresh * 1.4f + 1e-5f), 0.35f, 1.0f);
        if (strength > eng->pulse_env) eng->pulse_env = strength;
        eng->pulse_cooldown = 0.14f; /* max ~7 beats/sec */
    }

    /* Mood descriptors */
    float db = 20.0f * log10f(rms + 1e-6f);
    float energy_raw = clampf((db + 48.0f) / 38.0f, 0.0f, 1.0f) * activity;

    float centroid = (mag_sum > 1e-6) ? (float)(freq_weighted / mag_sum) : 0.0f;
    float brightness_raw = clampf((log2f(fmaxf(centroid, 100.0f) / 220.0f)) / 5.0f, 0.0f, 1.0f) * activity;

    float geom = flat_n ? expf((float)(log_mag_sum / flat_n)) : 0.0f;
    float arith = flat_n ? (float)(mag_sum / flat_n) : 1.0f;
    float flatness = clampf(geom / (arith + 1e-7f) * 2.2f, 0.0f, 1.0f) * activity;

    pthread_mutex_lock(&eng->lock);
    AudioSignals *s = &eng->current;
    /* Smooth updates */
    s->values[SIG_DRIVE_LOW]       = s->values[SIG_DRIVE_LOW]       * 0.55f + low  * 0.45f;
    s->values[SIG_DRIVE_MID]       = s->values[SIG_DRIVE_MID]       * 0.60f + mid  * 0.40f;
    s->values[SIG_DRIVE_HIGH]      = s->values[SIG_DRIVE_HIGH]      * 0.55f + high * 0.45f;
    s->values[SIG_DRIVE_PULSE]     = eng->pulse_env;
    s->values[SIG_MOOD_ENERGY]     = s->values[SIG_MOOD_ENERGY]     * 0.96f + energy_raw     * 0.04f;
    s->values[SIG_MOOD_BRIGHTNESS] = s->values[SIG_MOOD_BRIGHTNESS] * 0.94f + brightness_raw * 0.06f;
    s->values[SIG_MOOD_NOISINESS]  = s->values[SIG_MOOD_NOISINESS]  * 0.94f + flatness       * 0.06f;
    pthread_mutex_unlock(&eng->lock);
}

typedef struct {
    AudioEngine *eng;
    pa_mainloop *ml;
    pa_context *ctx;
    pa_stream *stream;
    bool failed;
} PulseSession;

static void stream_read_cb(pa_stream *s, size_t nbytes, void *userdata) {
    PulseSession *ps = userdata;
    AudioEngine *eng = ps->eng;
    const void *data = NULL;
    size_t len = nbytes;

    while (pa_stream_peek(s, &data, &len) >= 0 && len > 0) {
        if (data) {
            const float *samples = (const float *)data;
            size_t count = len / sizeof(float);
            for (size_t i = 0; i < count; i++) {
                eng->ring[eng->ring_pos] = samples[i];
                eng->ring_pos = (eng->ring_pos + 1) & (FFT_SIZE - 1);
                eng->samples_since_hop++;
                if (eng->samples_since_hop >= HOP_SIZE) {
                    eng->samples_since_hop = 0;
                    analyze_frame(eng);
                }
            }
        }
        pa_stream_drop(s);
    }
}

static void stream_state_cb(pa_stream *s, void *userdata) {
    PulseSession *ps = userdata;
    pa_stream_state_t st = pa_stream_get_state(s);
    if (st == PA_STREAM_READY) {
        fprintf(stderr, "[audio] Capturing live monitor: %s\n", pa_stream_get_device_name(s));
    } else if (st == PA_STREAM_FAILED || st == PA_STREAM_TERMINATED) {
        ps->failed = true;
    }
}

static void context_state_cb(pa_context *c, void *userdata) {
    PulseSession *ps = userdata;
    pa_context_state_t st = pa_context_get_state(c);
    if (st == PA_CONTEXT_READY) {
        pa_sample_spec ss = {
            .format = PA_SAMPLE_FLOAT32LE,
            .rate = SAMPLE_RATE,
            .channels = 1
        };
        pa_buffer_attr attr;
        memset(&attr, 0xFF, sizeof(attr));
        attr.fragsize = HOP_SIZE * sizeof(float);

        ps->stream = pa_stream_new(c, "Ember Wallpaper Analyzer", &ss, NULL);
        pa_stream_set_state_callback(ps->stream, stream_state_cb, ps);
        pa_stream_set_read_callback(ps->stream, stream_read_cb, ps);

        const char *dev = ps->eng->device[0] ? ps->eng->device : "@DEFAULT_MONITOR@";
        pa_stream_flags_t flags = (pa_stream_flags_t)(
            PA_STREAM_ADJUST_LATENCY | PA_STREAM_DONT_INHIBIT_AUTO_SUSPEND);
        if (pa_stream_connect_record(ps->stream, dev, &attr, flags) < 0) {
            fprintf(stderr, "[audio] Failed to connect record stream on %s\n", dev);
            ps->failed = true;
        }
    } else if (st == PA_CONTEXT_FAILED || st == PA_CONTEXT_TERMINATED) {
        ps->failed = true;
    }
}

static void *audio_thread_fn(void *arg) {
    AudioEngine *eng = arg;

    while (eng->running) {
        PulseSession ps;
        memset(&ps, 0, sizeof(ps));
        ps.eng = eng;
        ps.ml = pa_mainloop_new();
        pa_mainloop_api *api = pa_mainloop_get_api(ps.ml);
        ps.ctx = pa_context_new(api, "ember-wallpaper");
        pa_context_set_state_callback(ps.ctx, context_state_cb, &ps);

        if (pa_context_connect(ps.ctx, NULL, PA_CONTEXT_NOFLAGS, NULL) < 0) {
            ps.failed = true;
        }

        while (eng->running && !ps.failed) {
            pa_mainloop_prepare(ps.ml, 50000); /* 50ms timeout so shutdown is responsive */
            pa_mainloop_poll(ps.ml);
            pa_mainloop_dispatch(ps.ml);
        }

        if (ps.stream) {
            pa_stream_disconnect(ps.stream);
            pa_stream_unref(ps.stream);
        }
        if (ps.ctx) {
            pa_context_disconnect(ps.ctx);
            pa_context_unref(ps.ctx);
        }
        if (ps.ml) {
            pa_mainloop_free(ps.ml);
        }

        if (eng->running) {
            /* Decay signals to 0 while waiting to reconnect */
            pthread_mutex_lock(&eng->lock);
            memset(&eng->current, 0, sizeof(eng->current));
            pthread_mutex_unlock(&eng->lock);
            usleep(1000000);
        }
    }
    return NULL;
}

AudioEngine *audio_start(const char *device, bool demo_mode) {
    AudioEngine *eng = calloc(1, sizeof(*eng));
    if (!eng) return NULL;

    eng->demo_mode = demo_mode;
    eng->running = true;
    if (device && device[0]) {
        snprintf(eng->device, sizeof(eng->device), "%s", device);
    }
    pthread_mutex_init(&eng->lock, NULL);

    for (int i = 0; i < FFT_SIZE; i++) {
        eng->hann[i] = 0.5f * (1.0f - cosf(2.0f * (float)M_PI * i / (FFT_SIZE - 1)));
    }
    eng->fft_in = fftwf_alloc_real(FFT_SIZE);
    eng->fft_out = fftwf_alloc_complex(FFT_BINS);
    eng->fft_plan = fftwf_plan_dft_r2c_1d(FFT_SIZE, eng->fft_in, eng->fft_out, FFTW_ESTIMATE);

    if (!demo_mode) {
        pthread_create(&eng->thread, NULL, audio_thread_fn, eng);
    } else {
        fprintf(stderr, "[audio] Running in synthetic 124 BPM demo mode\n");
    }
    return eng;
}

void audio_get_signals(AudioEngine *eng, float dt, AudioSignals *out) {
    if (!eng) {
        memset(out, 0, sizeof(*out));
        return;
    }
    if (eng->demo_mode) {
        eng->demo_time += dt;
        double t = eng->demo_time;
        double bps = 124.0 / 60.0;
        double beat = fmod(t * bps, 1.0);
        double half = fmod(t * bps * 2.0, 1.0);
        double bar  = fmod(t * bps * 0.25, 1.0);

        out->values[SIG_DRIVE_PULSE]     = (float)exp(-beat * 9.0);
        out->values[SIG_DRIVE_LOW]       = (float)(0.25 + 0.70 * exp(-beat * 5.0));
        out->values[SIG_DRIVE_MID]       = (float)(0.35 + 0.45 * (0.5 + 0.5 * sin(t * 2.4)) + 0.2 * exp(-half * 7.0));
        out->values[SIG_DRIVE_HIGH]      = (float)(0.20 + 0.55 * exp(-fmod(t * bps * 2.0 + 0.5, 1.0) * 10.0));
        out->values[SIG_MOOD_ENERGY]     = (float)(0.55 + 0.30 * sin(bar * 2.0 * M_PI));
        out->values[SIG_MOOD_BRIGHTNESS] = (float)(0.45 + 0.30 * sin(t * 0.7));
        out->values[SIG_MOOD_NOISINESS]  = (float)(0.30 + 0.25 * (0.5 + 0.5 * cos(t * 1.1)));
        return;
    }

    pthread_mutex_lock(&eng->lock);
    *out = eng->current;
    pthread_mutex_unlock(&eng->lock);
}

void audio_stop(AudioEngine *eng) {
    if (!eng) return;
    eng->running = false;
    if (!eng->demo_mode) {
        pthread_join(eng->thread, NULL);
    }
    fftwf_destroy_plan(eng->fft_plan);
    fftwf_free(eng->fft_in);
    fftwf_free(eng->fft_out);
    pthread_mutex_destroy(&eng->lock);
    free(eng);
}
