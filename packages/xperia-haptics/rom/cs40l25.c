// SPDX-License-Identifier: GPL-2.0-only
/* PDX234 CS40L25A B1. Use the boot ROM's GPIO tone, no downloaded DSP. */
#include <linux/clk.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/hrtimer.h>
#include <linux/i2c.h>
#include <linux/input.h>
#include <linux/module.h>
#include <linux/mutex.h>
#include <linux/of.h>
#include <linux/regmap.h>
#include <linux/regulator/consumer.h>
#include <linux/workqueue.h>
#include "basic.h"

struct haptic {
	struct device *dev;
	struct regmap *map;
	struct gpio_desc *reset, *trig;
	struct work_struct work;
	struct hrtimer cutoff;
	spinlock_t lock;
	struct mutex preflight;
	ktime_t ready_at, tap_at, onset, rest_at;
	s64 elapsed_us;
	unsigned int length, level, prepared, taps;
	bool busy, cancel, suspended, fault, high;
};

/* Verify both lines before requesting either one as an output. */
static int validate_gpio(struct device *dev, const char *property,
			 unsigned int line, unsigned int flags)
{
	struct of_phandle_args pin;
	int ret;

	ret = of_parse_phandle_with_args(dev->of_node, property,
					 "#gpio-cells", 0, &pin);
	if (ret)
		return ret;
	if (!of_device_is_compatible(pin.np, "qcom,sm8550-tlmm") ||
	    pin.args_count != 2 || pin.args[0] != line || pin.args[1] != flags)
		ret = -EINVAL;
	of_node_put(pin.np);
	return ret;
}

static int expect(struct haptic *h, unsigned int addr, unsigned int val)
{
	unsigned int actual;
	int ret = regmap_read(h->map, addr, &actual);

	if (ret)
		return ret;
	if (actual == val)
		return 0;
	dev_err(h->dev, "ROM unexpected reg=%x value=%x\n", addr, actual);
	return -EIO;
}

static int ready(struct haptic *h)
{
	unsigned int amp, state;
	int ret = regmap_read(h->map, ROM_AMP, &amp);

	if (!ret)
		ret = regmap_read(h->map, ROM_STATE, &state);
	if (ret)
		return ret;
	if (basic_ready(amp, state))
		return 0;
	dev_err(h->dev, "ROM not ready amp=%x state=%x\n", amp, state);
	return -EIO;
}

static int prepare(struct haptic *h, unsigned int level)
{
	const struct { unsigned int reg, val; } codes[] = {
		{ ROM_FREQ, PDX_FREQ }, { ROM_LEVEL, level },
	};
	unsigned int v, start, halo, edge;
	int ret, i;

	if (!level || level > PDX_LEVEL || gpiod_get_raw_value(h->trig) != 0 ||
	    gpiod_get_raw_value(h->reset) != 0)
		return -EIO;
	msleep(10);
	gpiod_set_value(h->reset, 0);
	msleep(30);
	ret = expect(h, 0, 0x40a25a);
	if (!ret)
		ret = expect(h, 4, 0xb1);
	if (!ret)
		ret = regmap_read_poll_timeout(h->map, 0x1001c, v, v & BIT(1),
					       2000, 50000);
	if (!ret)
		ret = regmap_read(h->map, 0x10018, &v);
	if (ret || (v & BIT(31)))
		return ret ?: -EIO;
	ret = ready(h);
	if (!ret)
		ret = regmap_read(h->map, ROM_BEAT, &start);
	if (!ret)
		ret = regmap_read_poll_timeout(h->map, ROM_BEAT, v, v != start,
					       5000, 150000);
	if (!ret)
		ret = regmap_read(h->map, ROM_HALO, &halo);
	if (!ret)
		ret = regmap_read(h->map, ROM_EDGE, &edge);
	if (ret)
		return ret;
	dev_info_once(h->dev, "ROM B1 halo=%x edge=%x beat=%x..%x\n",
		      halo, edge, start, v);
	if (halo != 2)
		return -EIO;

	for (i = 0; i < ARRAY_SIZE(codes); i++) {
		ret = regmap_write(h->map, codes[i].reg, codes[i].val);
		if (ret)
			return ret;
	}
	/* The ROM can normalize the bootloader duration word asynchronously.
	 * Keep its power-on value and use the GPIO timer for the stop.
	 */
	usleep_range(9000, 10500);
	for (i = 0; i < ARRAY_SIZE(codes); i++) {
		ret = expect(h, codes[i].reg, codes[i].val);
		if (ret)
			return ret;
	}
	ret = expect(h, ROM_DURATION, ROM_DEFAULT_DURATION);
	return ret ?: ready(h);
}

static void off(struct haptic *h)
{
	gpiod_set_value(h->trig, 0);
	gpiod_set_value(h->reset, 1);
}

/* Independent of the worker, including when an I2C transaction blocks. */
static void stop_gpio(struct haptic *h)
{
	off(h);
	if (h->high)
		h->elapsed_us = ktime_us_delta(ktime_get(), h->onset);
	h->high = false;
	h->prepared = 0;
}

static enum hrtimer_restart cutoff(struct hrtimer *timer)
{
	struct haptic *h = container_of(timer, struct haptic, cutoff);

	spin_lock(&h->lock);
	stop_gpio(h);
	spin_unlock(&h->lock);
	return HRTIMER_NORESTART;
}

static void pulse(struct work_struct *work)
{
	struct haptic *h = container_of(work, struct haptic, work);
	unsigned int state = 0, active = 0, amp = 0;
	bool started = false;
	unsigned long flags;
	int ret;

	hrtimer_cancel(&h->cutoff);
	spin_lock_irqsave(&h->lock, flags);
	if (h->cancel || h->suspended) {
		spin_unlock_irqrestore(&h->lock, flags);
		ret = 0;
		goto done;
	}
	if (h->prepared && h->prepared != h->level)
		stop_gpio(h);
	ret = h->prepared ? 0 : -EAGAIN;
	h->prepared = 0;
	spin_unlock_irqrestore(&h->lock, flags);
	if (ret)
		ret = prepare(h, h->level);
	else
		ret = ready(h);

	spin_lock_irqsave(&h->lock, flags);
	if (ret || h->cancel || h->suspended) {
		spin_unlock_irqrestore(&h->lock, flags);
		goto done;
	}
	started = true;
	h->high = true;
	h->onset = ktime_get();
	if (!ktime_before(h->onset, h->rest_at))
		h->taps = 0;
	if (h->length <= PDX_TAP_MS && h->taps < PDX_BURST_TAPS)
		h->taps++;
	h->rest_at = ktime_add_ms(h->onset, PDX_REST_MS);
	hrtimer_start(&h->cutoff, ms_to_ktime(h->length), HRTIMER_MODE_REL);
	gpiod_set_value(h->trig, 1);
	spin_unlock_irqrestore(&h->lock, flags);

	/* Only sample early in the pulse. The Sony stop sequence asserts
	 * reset immediately after TRG1 falls. I2C then no longer responds.
	 */
	while (READ_ONCE(h->high)) {
		usleep_range(1000, 1400);
		if (!READ_ONCE(h->high) || active >= 2 ||
		    ktime_us_delta(ktime_get(), h->onset) + 3500 >= h->length * 1000)
			continue;
		ret = regmap_read(h->map, ROM_AMP, &amp);
		if (!ret && amp == 1)
			ret = regmap_read(h->map, ROM_STATE, &state);
		if (ret || amp != 1 || state > 2) {
			ret = ret ?: -EIO;
			break;
		}
		if (basic_active(state))
			active++;
	}
done:
	hrtimer_cancel(&h->cutoff);
	spin_lock_irqsave(&h->lock, flags);
	stop_gpio(h);
	spin_unlock_irqrestore(&h->lock, flags);
	if (started) {
		if (!ret && !READ_ONCE(h->cancel) && !active)
			ret = -ENODATA;
		if (!ret && (gpiod_get_raw_value(h->trig) != 0 ||
			     gpiod_get_raw_value(h->reset) != 0))
			ret = -EIO;
		if (!ret && !READ_ONCE(h->cancel)) {
			/* Recheck OTP, heartbeat and idle status with TRG1 low. */
			ret = prepare(h, PDX_LEVEL);
			off(h);
		}
		dev_info_ratelimited(h->dev,
			"ROM pulse us=%lld code=%u active=%u state=%u amp=%x recheck=%d ms=%u\n",
			h->elapsed_us, h->level, active, state, amp, ret, h->length);
	}
	spin_lock_irqsave(&h->lock, flags);
	h->high = false;
	h->fault |= !!ret;
	h->busy = false;
	h->ready_at = ktime_add_ms(ktime_get(), PDX_GAP_MS);
	/* Short-to-short only. Never relax the guard on either side of a
	 * stronger effect. A stop after TRG1 rose still consumes a slot.
	 */
	h->tap_at = started && h->length <= PDX_TAP_MS ?
		ktime_add_ms(h->onset, PDX_TAP_GAP_MS) : h->ready_at;
	spin_unlock_irqrestore(&h->lock, flags);
	if (ret)
		dev_err(h->dev, "ROM inhibited rc=%d\n", ret);
}

static void stop_locked(struct haptic *h)
{
	h->cancel = true;
	if (h->high || h->prepared)
		stop_gpio(h);
}

static unsigned int magnitude(const struct ff_effect *e)
{
	if (e->type == FF_PERIODIC)
		return 2 * abs((int)e->u.periodic.magnitude);
	return max(e->u.rumble.strong_magnitude, e->u.rumble.weak_magnitude);
}

static bool cooling_down(struct haptic *h, unsigned int ms, bool upload)
{
	ktime_t check_at = ktime_get();

	if (ms > PDX_TAP_MS || h->tap_at == h->ready_at)
		return ktime_before(check_at, h->ready_at);
	/* Cold preparation takes at least 49 ms with TRG1 low. Even if it
	 * finishes early, playback checks the full interval under the lock.
	 */
	if (upload)
		check_at = ktime_add_ms(check_at, 49);
	return ktime_before(check_at, h->tap_at);
}

/* Called under h->lock. Count starts, not uploads. A held or repeatedly
 * cancelled effect cannot replenish the burst allowance without a rest.
 */
static unsigned int effect_level(struct haptic *h, unsigned int ms,
				 unsigned int mag)
{
	unsigned int level = basic_level(mag);

	if (ms <= PDX_TAP_MS && h->taps >= PDX_BURST_TAPS &&
	    ktime_before(ktime_get(), h->rest_at) && level > PDX_TAP_LEVEL)
		return PDX_TAP_LEVEL;
	return level;
}

static int playback(struct input_dev *input, int id, int value)
{
	struct haptic *h = input_get_drvdata(input);
	struct ff_effect *e = &input->ff->effects[id];
	unsigned int mag = magnitude(e);
	unsigned int ms = basic_length(e->replay.length, mag);
	int ret = 0;

	spin_lock(&h->lock);
	if (value <= 0 || !ms) {
		stop_locked(h);
	} else if (ms < 7) {
		ret = -EINVAL;
	} else if (h->fault || h->suspended) {
		ret = -EIO;
	} else if (h->busy || cooling_down(h, ms, false)) {
		ret = -EBUSY;
	} else {
		h->level = effect_level(h, ms, mag);
		/* A rest may expire between upload and playback. Keep the
		 * prepared lower setting instead of delaying the tap.
		 */
		if (ms <= PDX_TAP_MS && h->prepared == PDX_TAP_LEVEL &&
		    h->level > PDX_TAP_LEVEL)
			h->level = h->prepared;
		h->busy = true;
		h->cancel = false;
		h->length = ms;
		schedule_work(&h->work);
	}
	spin_unlock(&h->lock);
	return ret;
}

static int upload(struct input_dev *input, struct ff_effect *effect,
		  struct ff_effect *old)
{
	struct haptic *h = input_get_drvdata(input);
	unsigned int level;
	unsigned long flags;
	int ret;

	/* This resonant actuator can only produce the board's fixed tone.
	 * Accept sine effects as short bursts, never arbitrary sample data.
	 */
	if (effect->replay.delay || (effect->replay.length && effect->replay.length < 7))
		return -EINVAL;
	if (effect->type == FF_PERIODIC) {
		if (effect->u.periodic.waveform != FF_SINE || effect->u.periodic.offset)
			return -EINVAL;
	} else if (effect->type != FF_RUMBLE) {
		return -EINVAL;
	}

	/* Short feedbackd effects may be erased before a cold start finishes.
	 * EVIOCSFF may sleep. Prepare here, keeping TRG1 low until EV_FF.
	 * Unused preparations expire with reset asserted after 100 ms.
	 */
	if (!magnitude(effect) || !effect->replay.length || effect->replay.length >= 100)
		return 0;
	mutex_lock(&h->preflight);
	spin_lock_irqsave(&h->lock, flags);
	if (h->suspended || h->fault || h->busy ||
	    cooling_down(h, effect->replay.length, true)) {
		ret = h->suspended || h->fault ? -EIO : -EBUSY;
		goto out;
	}
	h->busy = true;
	h->cancel = false;
	level = effect_level(h, effect->replay.length, magnitude(effect));
	stop_gpio(h);
	spin_unlock_irqrestore(&h->lock, flags);
	hrtimer_cancel(&h->cutoff);
	ret = prepare(h, level);
	spin_lock_irqsave(&h->lock, flags);
	h->busy = false;
	h->fault |= !!ret;
	if (ret || h->suspended || h->cancel) {
		stop_gpio(h);
		ret = ret ?: -ECANCELED;
	} else {
		h->prepared = level;
		hrtimer_start(&h->cutoff, ms_to_ktime(100), HRTIMER_MODE_REL);
	}
out:
	spin_unlock_irqrestore(&h->lock, flags);
	mutex_unlock(&h->preflight);
	return ret;
}

static void quiesce(void *data)
{
	struct haptic *h = data;
	unsigned long flags;

	spin_lock_irqsave(&h->lock, flags);
	h->suspended = true;
	stop_locked(h);
	spin_unlock_irqrestore(&h->lock, flags);
	mutex_lock(&h->preflight);
	flush_work(&h->work);
	hrtimer_cancel(&h->cutoff);
	off(h);
	mutex_unlock(&h->preflight);
}

static int sleep_rom(struct device *dev)
{
	quiesce(dev_get_drvdata(dev));
	return 0;
}

static int wake_rom(struct device *dev)
{
	struct haptic *h = dev_get_drvdata(dev);
	unsigned long flags;

	spin_lock_irqsave(&h->lock, flags);
	h->suspended = false;
	spin_unlock_irqrestore(&h->lock, flags);
	return 0;
}

static void shutdown_rom(struct i2c_client *client)
{
	quiesce(i2c_get_clientdata(client));
}

static DEFINE_SIMPLE_DEV_PM_OPS(rom_pm, sleep_rom, wake_rom);

static int probe_rom(struct i2c_client *client)
{
	static const struct regmap_config config = {
		.reg_bits = 32, .val_bits = 32, .reg_stride = 4,
		.reg_format_endian = REGMAP_ENDIAN_BIG,
		.val_format_endian = REGMAP_ENDIAN_BIG,
		.max_register = ROM_AMP,
	};
	static const char * const rails[] = { "va", "vp" };
	struct device *dev = &client->dev;
	struct input_dev *input;
	struct haptic *h;
	struct clk *clk;
	int ret;

	if (!of_machine_is_compatible("sony,pdx234") || client->addr != 0x40 ||
	    !of_device_is_compatible(dev->of_node, "cirrus,cs40l25a"))
		return -ENODEV;
	h = devm_kzalloc(dev, sizeof(*h), GFP_KERNEL);
	if (!h)
		return -ENOMEM;
	i2c_set_clientdata(client, h);
	h->dev = dev;
	spin_lock_init(&h->lock);
	mutex_init(&h->preflight);
	INIT_WORK(&h->work, pulse);
	hrtimer_setup(&h->cutoff, cutoff, CLOCK_MONOTONIC, HRTIMER_MODE_REL);
	h->map = devm_regmap_init_i2c(client, &config);
	if (IS_ERR(h->map))
		return PTR_ERR(h->map);
	ret = devm_regulator_bulk_get_enable(dev, ARRAY_SIZE(rails), rails);
	if (ret)
		return ret;
	clk = devm_clk_get_optional_enabled(dev, NULL);
	if (IS_ERR(clk))
		return PTR_ERR(clk);
	ret = validate_gpio(dev, "reset-gpios", 66, 1);
	if (!ret)
		ret = validate_gpio(dev, "trigger-gpios", 128, 0);
	if (ret)
		return dev_err_probe(dev, ret, "unexpected haptic GPIOs\n");
	h->reset = devm_gpiod_get(dev, "reset", GPIOD_OUT_HIGH);
	if (IS_ERR(h->reset))
		return PTR_ERR(h->reset);
	if (!gpiod_is_active_low(h->reset) || gpiod_cansleep(h->reset))
		return -EINVAL;
	h->trig = devm_gpiod_get(dev, "trigger", GPIOD_OUT_LOW);
	if (IS_ERR(h->trig))
		return dev_err_probe(dev, PTR_ERR(h->trig), "ROM trigger unavailable\n");
	if (gpiod_is_active_low(h->trig) || gpiod_cansleep(h->trig))
		return -EINVAL;
	ret = devm_add_action_or_reset(dev, quiesce, h);
	if (ret)
		return ret;
	ret = prepare(h, PDX_LEVEL);
	off(h);
	if (ret)
		return dev_err_probe(dev, ret, "ROM preflight failed\n");

	input = devm_input_allocate_device(dev);
	if (!input)
		return -ENOMEM;
	input->name = "cs40l25-haptics";
	input->id.bustype = BUS_I2C;
	input_set_drvdata(input, h);
	input_set_capability(input, EV_FF, FF_RUMBLE);
	input_set_capability(input, EV_FF, FF_PERIODIC);
	input_set_capability(input, EV_FF, FF_SINE);
	ret = input_ff_create(input, 1);
	if (ret)
		return ret;
	input->ff->upload = upload;
	input->ff->playback = playback;
	ret = input_register_device(input);
	if (!ret)
		dev_info(dev, "ROM idle verified, trigger low, reset asserted\n");
	return ret;
}

static const struct of_device_id rom_of[] = {
	{ .compatible = "cirrus,cs40l25a" }, {}
};
MODULE_DEVICE_TABLE(of, rom_of);
static const struct i2c_device_id rom_id[] = {
	{ "cs40l25a" }, {}
};
MODULE_DEVICE_TABLE(i2c, rom_id);
static struct i2c_driver rom_driver = {
	.driver = {
		.name = "cs40l25",
		.of_match_table = rom_of,
		.pm = pm_sleep_ptr(&rom_pm),
	},
	.probe = probe_rom,
	.shutdown = shutdown_rom,
	.id_table = rom_id,
};
module_i2c_driver(rom_driver);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("Sony PDX234 CS40L25A B1 Basic ROM short rumble");
