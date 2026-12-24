// SPDX-License-Identifier: MIT
// Speaker-only, 48 kHz stereo S16_LE. Keep all processing stream-local.
#include <alsa/asoundlib.h>
#include <alsa/pcm_external.h>
#include <limits.h>
#include <unistd.h>

// Symmetric Q15 kernel fitted to measured playback response. Nonnegative
// weights sum to unity, so a channel cannot exceed its input peak.
static const int weights[] = {
    25750, 1867, 608, 412, 268, 161, 91, 50, 26, 13, 7, 3, 2, 1
};
enum { delay = sizeof weights / sizeof weights[0] - 1, taps = 2 * delay + 1 };

struct speaker {
    snd_pcm_extplug_t pcm;
    int16_t history[2][taps];
    unsigned head;
    int enabled;
};

static int16_t filter(struct speaker *s, int channel, int16_t input)
{
    int16_t *h = s->history[channel];
    h[s->head] = input;
    unsigned center = (s->head + taps - delay) % taps;
    int32_t sum = weights[0] * h[center];
    for (unsigned k = 1; k <= delay; ++k)
        sum += weights[k] * (h[(center + k) % taps] + h[(center + taps - k) % taps]);
    return (sum + (sum < 0 ? -16384 : 16384)) / 32768;
}

static int prepare(snd_pcm_extplug_t *pcm)
{
    struct speaker *s = pcm->private_data;
    memset(s->history, 0, sizeof s->history);
    s->head = 0;
    s->enabled = pcm->rate == 48000;
    // Respect the old user's opt-out without loading the vendor runtime.
    const char *home = getenv("HOME");
    char path[PATH_MAX];
    if (access("/run/pdx234-dap-off", F_OK) == 0)
        s->enabled = 0;
    if (home && *home == '/') {
        int len = snprintf(path, sizeof path, "%s/.config/pdx234-dap-off", home);
        if (len < 0 || len >= (int)sizeof path || access(path, F_OK) == 0)
            s->enabled = 0;
    }
    return 0;
}

static char *sample(const snd_pcm_channel_area_t *area, snd_pcm_uframes_t index)
{
    return (char *)area->addr + area->first / 8 + index * (area->step / 8);
}

static snd_pcm_sframes_t transfer(snd_pcm_extplug_t *pcm,
        const snd_pcm_channel_area_t *dst, snd_pcm_uframes_t doff,
        const snd_pcm_channel_area_t *src, snd_pcm_uframes_t soff,
        snd_pcm_uframes_t count)
{
    struct speaker *s = pcm->private_data;
    for (snd_pcm_uframes_t i = 0; i < count; i++) {
        for (unsigned c = 0; c < 2; c++) {
            int16_t x;
            memcpy(&x, sample(&src[c], soff + i), sizeof x);
            if (s->enabled)
                x = filter(s, c, x);
            memcpy(sample(&dst[c], doff + i), &x, sizeof x);
        }
        s->head = (s->head + 1) % taps;
    }
    return count;
}

static int close_pcm(snd_pcm_extplug_t *pcm)
{
    free(pcm->private_data);
    return 0;
}

static const snd_pcm_extplug_callback_t ops = {
    .transfer = transfer, .close = close_pcm, .init = prepare
};

SND_PCM_PLUGIN_DEFINE_FUNC(xperia_eq)
{
    snd_config_t *slave;
    if (stream != SND_PCM_STREAM_PLAYBACK || snd_config_search(conf, "slave", &slave) < 0)
        return -EINVAL;
    struct speaker *s = calloc(1, sizeof *s);
    if (!s)
        return -ENOMEM;
    s->pcm = (snd_pcm_extplug_t) {
        .version = SND_PCM_EXTPLUG_VERSION, .name = "Xperia speaker EQ",
        .callback = &ops, .private_data = s
    };
    int rc = snd_pcm_extplug_create(&s->pcm, name, root, slave, stream, mode);
    if (rc < 0) {
        free(s);
        return rc;
    }
    for (int side = 0; side < 2; ++side) {
        int (*set)(snd_pcm_extplug_t *, int, unsigned) =
            side ? snd_pcm_extplug_set_slave_param : snd_pcm_extplug_set_param;
        rc = set(&s->pcm, SND_PCM_EXTPLUG_HW_CHANNELS, 2);
        if (rc >= 0)
            rc = set(&s->pcm, SND_PCM_EXTPLUG_HW_FORMAT, SND_PCM_FORMAT_S16_LE);
        if (rc < 0) {
            snd_pcm_extplug_delete(&s->pcm);
            return rc;
        }
    }
    *pcmp = s->pcm.pcm;
    return 0;
}
SND_PCM_PLUGIN_SYMBOL(xperia_eq);
