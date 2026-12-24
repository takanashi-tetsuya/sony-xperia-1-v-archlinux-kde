/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef PDX234_BASIC_H
#define PDX234_BASIC_H

/* CS40L25A B1, Basic application in mask ROM. Values are register codes. */
#define ROM_HALO       0x02800154
#define ROM_BEAT       0x02800158
#define ROM_STATE      0x0280015c
#define ROM_EDGE       0x02800178
#define ROM_FREQ       0x0280017c
#define ROM_LEVEL      0x02800180
#define ROM_DURATION   0x02800184
#define ROM_AMP        0x0280018c

#define PDX_FREQ       169
#define PDX_LEVEL      170
#define ROM_DEFAULT_DURATION 125
#define PDX_MAX_MS     16
#define PDX_GAP_MS     500
#define PDX_TAP_MS     12
#define PDX_TAP_WIDTH  8
#define PDX_TAP_GAP_MS 125
#define PDX_BURST_TAPS 8
#define PDX_REST_MS    5000
/* Bound sustained feedback after the first eight taps. This
 * is a command limit, not a model of coil heating or acceleration.
 */
#define PDX_TAP_COUNT  (PDX_GAP_MS / PDX_TAP_GAP_MS)
#define PDX_TAP_LEVEL  (PDX_LEVEL * PDX_MAX_MS / PDX_TAP_COUNT / PDX_TAP_WIDTH)

static inline int basic_ready(unsigned int amp, unsigned int state)
{
	/* Accept only BOOT_DONE, including no temperature warning. */
	return amp == 1 && state == 0;
}

static inline int basic_active(unsigned int state)
{
	return state == 1 || state == 2;
}

static inline unsigned int basic_length(unsigned int ms, unsigned int magnitude)
{
	if (!magnitude || !ms)
		return 0;
	if (ms <= PDX_TAP_MS && ms > PDX_TAP_WIDTH)
		return PDX_TAP_WIDTH;
	return ms > PDX_MAX_MS ? PDX_MAX_MS : ms;
}

/* Map the requested magnitude into the tested range of register codes.
 * No claim of linear acceleration. Never exceed the board boot tone.
 */
static inline unsigned int basic_level(unsigned int magnitude)
{
	if (magnitude >= 65535)
		return PDX_LEVEL;
	return (magnitude * PDX_LEVEL + 65534) / 65535;
}
#endif
