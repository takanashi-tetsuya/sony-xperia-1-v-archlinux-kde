// SPDX-License-Identifier: GPL-2.0-only
#include <assert.h>
#include <stdlib.h>
#define max(a,b) ((a) > (b) ? (a) : (b))
#include <errno.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include "basic.h"

typedef int spinlock_t;
typedef long ktime_t, s64;
#define ktime_us_delta(a,b) ((a)-(b))
struct work_struct { int queued; };
struct hrtimer { long due; };
struct mutex { int held; };
#define mutex_lock(m) assert(!(m)->held++)
#define mutex_unlock(m) assert(!--(m)->held)
struct device { void *data; };
struct gpio_desc { int high, invert; };
enum hrtimer_restart { HRTIMER_NORESTART, HRTIMER_RESTART };
struct ff_effect {
	unsigned type;
	struct { unsigned length, delay; } replay;
	struct { struct { int strong_magnitude, weak_magnitude; } rumble; struct { int waveform, magnitude, offset; } periodic; } u;
};
struct ff_device { struct ff_effect effects[1]; };
struct input_dev { struct ff_device *ff; void *data; };
#define FF_RUMBLE 1
#define FF_PERIODIC 2
#define FF_SINE 3
#define dev_get_drvdata(d) ((d)->data)
#define input_get_drvdata(d) ((d)->data)
#define ARRAY_SIZE(a) (sizeof(a)/sizeof(*(a)))
#define BIT(b) (1U << (b))
#define container_of(ptr,t,member) ((t *)((char *)(ptr) - offsetof(t, member)))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,v) ((x) = (v))
#define dev_err(...) ((void)0)
#define dev_info_once(...) ((void)0)
#define dev_info_ratelimited(...) ((void)0)
#define spin_lock_irqsave(l,f) ((f) = 0)
#define spin_unlock_irqrestore(l,f) ((void)(f))
#define spin_lock(l) ((void)0)
#define spin_unlock(l) ((void)0)
#define schedule_work(w) ((w)->queued = 1)
#define flush_work(w) assert(!(w)->queued)
#define ktime_get() now
#define ktime_before(a,b) ((a)<(b))
#define ktime_add_ms(a,b) ((a)+ms_to_ktime(b))
#define ms_to_ktime(m) ((m)*1000L)
#define hrtimer_start(t,delta,mode) ((t)->due = now+(delta))
#define hrtimer_forward_now(t,delta) ((t)->due = now+(delta))
#define hrtimer_cancel(t) ((t)->due = 0)
#define msleep(ms) advance((ms)*1000)
#define usleep_range(lo,hi) advance(lo)
#define regmap_read_poll_timeout(map,reg,v,ok,step,timeout) ({ \
	long until = now + (timeout); int rc; \
	for (;;) { rc = regmap_read(map,reg,&(v)); if (rc || (ok)) break; \
		if (now >= until) { rc=-ETIMEDOUT; break; } advance(step); } rc; })

static long now, onset, width;
static void advance(long us);
struct regmap;
static int regmap_read(struct regmap *, unsigned int, unsigned int *);
static int regmap_write(struct regmap *, unsigned int, unsigned int);
static int gpiod_get_raw_value(struct gpio_desc *g) { return g->high; }
static void gpiod_set_value(struct gpio_desc *g, int value);

/* driver */

static struct haptic h;
static struct gpio_desc trig, reset;
static struct ff_device ff;
static struct input_dev input = { &ff, &h };
static struct device dev = { &h };
static unsigned level, freq, duration, accesses, fail_at, starts, bad_amp, fault_play;
static bool no_beat, stalled, mismatch, busy_rom, otp_error;
static void advance(long us)
{
	long end = now + us;
	while (h.cutoff.due && h.cutoff.due <= end) {
		now = h.cutoff.due;
		h.cutoff.due = 0;
		cutoff(&h.cutoff);
	}
	now = end;
}

static void gpiod_set_value(struct gpio_desc *g, int value)
{
	if (g == &trig && value) {
		assert(!g->high && reset.high && h.cutoff.due > now);
		assert(freq == 169 && level == h.level && level > 0 && level <= 170 && duration == 125);
		assert(!bad_amp && !no_beat && !mismatch && !otp_error);
		starts++;
		onset = now;
	}
	if (g == &trig && !value && g->high) {
		width = now - onset;
		assert(width <= 16000);
	}
	g->high = value ^ g->invert;
}

static int regmap_read(struct regmap *m, unsigned reg, unsigned *v)
{
	if (++accesses == fail_at || !reset.high)
		return -EIO;
	if (trig.high && stalled) {
		advance(1000000);
		assert(!trig.high && !reset.high);
		return -EIO;
	}
	switch (reg) {
	case 0: *v = 0x40a25a; break;
	case 4: *v = 0xb1; break;
	case 0x1001c: *v = 2; break;
	case 0x10018: *v = otp_error ? BIT(31) : 0; break;
	case ROM_AMP: *v = 1 | bad_amp | (trig.high ? fault_play : 0); break;
	case ROM_HALO: *v = 2; break;
	case ROM_EDGE: *v = 0; break;
	case ROM_STATE: *v = trig.high || busy_rom; break;
	case ROM_BEAT: *v = no_beat ? 11 : now / 8000; break;
	case ROM_FREQ: *v = freq + mismatch; break;
	case ROM_LEVEL: *v = level; break;
	case ROM_DURATION: *v = duration; break;
	default: assert(0);
	}
	return 0;
}

static int regmap_write(struct regmap *m, unsigned reg, unsigned v)
{
	assert(reset.high && !trig.high);
	if (++accesses == fail_at)
		return -EIO;
	switch (reg) {
	case ROM_FREQ: freq = v; break;
	case ROM_LEVEL: level = v; break;
	case ROM_DURATION: assert(0); break;
	default: assert(0);
	}
	return 0;
}

static void init(void)
{
	h = (struct haptic){ .trig=&trig, .reset=&reset };
	reset = (struct gpio_desc){ .invert=1 };
	trig = (struct gpio_desc){0};
	now = width = 0;
	duration = 125;
	freq = level = starts = accesses = bad_amp = fault_play = fail_at = 0;
	no_beat = stalled = mismatch = busy_rom = otp_error = false;
	ff.effects[0] = (struct ff_effect){ .type=FF_RUMBLE, .replay.length=65535 };
	ff.effects[0].u.rumble.strong_magnitude = 65535;
}

static void run(void)
{
	assert(!playback(&input, 0, 1));
	assert(h.work.queued);
	h.work.queued = 0;
	pulse(&h.work);
	assert(!trig.high && !reset.high && !h.cutoff.due && !h.busy);
}

static void repeat_taps(void)
{
	assert(PDX_TAP_LEVEL == 85);
	assert(4 * PDX_TAP_LEVEL * PDX_TAP_WIDTH <= PDX_LEVEL * PDX_MAX_MS);
	for (unsigned ms = 7; ms <= 12; ms++) {
		init();
		ff.effects[0].replay.length = ms;
		for (unsigned i = 0; i < 64; i++) {
			long when = i * 150000L, last = onset;
			assert(when >= now);
			advance(when - now);
			assert(!upload(&input, ff.effects, NULL));
			run();
			assert(!h.fault && starts == i + 1 && width == (ms > 8 ? 8 : ms) * 1000);
			assert(h.level == (i < 8 ? 170 : 85) && (!i || onset - last >= 125000));
			assert(playback(&input, 0, 1) == -EBUSY);
			ff.effects[0].replay.length = 13;
			assert(upload(&input, ff.effects, NULL) == -EBUSY);
			assert(playback(&input, 0, 1) == -EBUSY);
			ff.effects[0].replay.length = ms;
		}
		advance(5000000);
		ff.effects[0].u.rumble.strong_magnitude = 5000;
		assert(!upload(&input, ff.effects, NULL));
		run();
		assert(h.level == basic_level(5000));
		ff.effects[0].u.rumble.strong_magnitude = 65535;
		advance(150000);
		assert(!upload(&input, ff.effects, NULL));
		run();
		assert(h.level == 170);
		advance(500000);
		ff.effects[0].replay.length = 13;
		run();
		assert(h.level == 170);
		ff.effects[0].replay.length = ms;
		advance(499999);
		assert(upload(&input, ff.effects, NULL) == -EBUSY);
		assert(playback(&input, 0, 1) == -EBUSY);
		advance(1);
		assert(!upload(&input, ff.effects, NULL));
		run();
		assert(now < onset + 125000);
		advance(onset + 124999 - now);
		assert(playback(&input, 0, 1) == -EBUSY);
		advance(1);
		run();
	}
	init();
	ff.effects[0].replay.length = 10;
	assert(!upload(&input, ff.effects, NULL));
	run();
	advance(150000);
	assert(!upload(&input, ff.effects, NULL));
	fault_play = BIT(3);
	run();
	assert(h.fault && width <= 1000);
	advance(500000);
	assert(upload(&input, ff.effects, NULL) == -EIO);
	assert(playback(&input, 0, 1) == -EIO);
	puts("6 x 64 short taps at 150 ms, mixed guards and repeat fault passed");
}

static void check_rest(void)
{
	init();
	ff.effects[0].replay.length = 10;
	for (unsigned i=0; i<8; ++i) {
		assert(!upload(&input, ff.effects, NULL));
		run();
		assert(h.level == 170);
		advance(150000);
	}
	long restore = onset + 5000000;
	assert(!sleep_rom(&dev) && !wake_rom(&dev));
	assert(now < restore - 50000);
	advance(restore - 50000 - now);
	assert(!upload(&input, ff.effects, NULL));
	assert(now >= restore);
	assert(h.prepared == 85);
	run();
	assert(h.level == 85 && width == 8000);
	printf("verified rest boundary during preparation and PM\n");
}

int main(void)
{
	check_rest();
	repeat_taps();
	init();
	assert(!basic_level(0) && basic_level(65536) == 170);
	for (unsigned m=1; m<=65535; ++m)
		assert(basic_level(m) >= basic_level(m-1) && basic_level(m) <= 170);
	run();
	assert(starts == 1 && width == 16000 && !h.fault);
	unsigned total = accesses;
	init();
	ff.effects[0].type = FF_PERIODIC;
	assert(upload(&input, ff.effects, NULL) == -EINVAL);
	ff.effects[0].u.periodic.waveform = FF_SINE;
	assert(upload(&input, ff.effects, NULL) == 0);
	assert(!playback(&input, 0, 1) && !h.work.queued);
	ff.effects[0].u.periodic.magnitude = 1200;
	run();
	assert(width == 16000 && starts == 1 && !h.fault);
	ff.effects[0].u.periodic.offset = 1;
	assert(upload(&input, ff.effects, NULL) == -EINVAL);
	assert(playback(&input, 0, 1) == -EBUSY);
	advance(500000);
	ff.effects[0].u.periodic.offset = 0;
	ff.effects[0].replay.length = 7;
	run();
	assert(starts == 2 && width == 7000 && !h.fault);
	advance(500000);
	ff.effects[0].replay.length = 6;
	assert(upload(&input, ff.effects, NULL) == -EINVAL);
	assert(playback(&input, 0, 1) == -EINVAL);
	ff.effects[0].replay.length = 16;
	assert(!sleep_rom(&dev) && playback(&input, 0, 1) == -EIO && !wake_rom(&dev));
	init();
	ff.effects[0].replay.length = 7;
	assert(!upload(&input, ff.effects, NULL) && !trig.high && reset.high);
	assert(h.prepared == PDX_LEVEL && !starts);
	advance(100000);
	assert(!h.prepared && !reset.high && !starts);
	assert(!upload(&input, ff.effects, NULL));
	assert(!sleep_rom(&dev) && !trig.high && !reset.high && !h.prepared);
	assert(upload(&input, ff.effects, NULL) == -EIO);
	assert(!wake_rom(&dev));
	assert(!upload(&input, ff.effects, NULL));
	long before = now;
	run();
	assert(width == 7000 && starts == 1 && onset == before);
	assert(upload(&input, ff.effects, NULL) == -EBUSY);
	init(); fail_at = 1; ff.effects[0].replay.length = 12;
	assert(upload(&input, ff.effects, NULL) == -EIO && h.fault);
	assert(!trig.high && !reset.high && !starts && !h.busy);
	for (unsigned i=1; i<=total; ++i) {
		init(); fail_at = i; run();
		assert(h.fault && playback(&input, 0, 1) == -EIO);
	}
	for (unsigned bit=1; bit<32; ++bit) {
		init(); bad_amp = BIT(bit); run(); assert(h.fault && !starts);
		init(); fault_play = BIT(bit); run(); assert(h.fault && width <= 1000);
	}
	init(); duration = 250; run(); assert(h.fault && !starts);
	init(); mismatch = true; run(); assert(h.fault && !starts);
	init(); no_beat = true; run(); assert(h.fault && !starts);
	init(); busy_rom = true; run(); assert(h.fault && !starts);
	init(); otp_error = true; run(); assert(h.fault && !starts);
	init(); stalled = true; run(); assert(h.fault && width == 16000);
	init(); assert(!playback(&input, 0, 1)); assert(!playback(&input, 0, 0));
	pulse(&h.work);
	assert(!starts && !reset.high);
	assert(!basic_length(0,1) && !basic_length(16,0) && basic_length(5,1) == 5);
	printf("%u bus failure points, 62 status faults, stall, stop and PM gates passed\n", total);
}
