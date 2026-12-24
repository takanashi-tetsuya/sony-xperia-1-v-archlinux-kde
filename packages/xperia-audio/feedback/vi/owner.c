// SPDX-License-Identifier: GPL-2.0
/* Included only in the diagnostic CS35L45 module. No changes to DSP or gain. */
static unsigned int vi_side;
module_param(vi_side, uint, 0600);

static DEFINE_MUTEX(vi_mutex);
static struct cs35l45_private *vi_owner;
static bool vi_fault;
#define VI_TX_MASK GENMASK(4, 0)
#define VI_SLOTS (CS35L45_ASP_TX1_SLOT_MASK | CS35L45_ASP_TX2_SLOT_MASK)

static int vi_check(struct cs35l45_private *cs, unsigned int reg,
		    unsigned int mask, unsigned int wanted)
{
	unsigned int value;
	int ret = regmap_read_bypassed(cs->regmap, reg, &value);

	if (ret)
		return ret;
	return (value & mask) == wanted ? 0 : -EIO;
}

static int vi_idle(struct cs35l45_private *cs)
{
	int ret = vi_check(cs, CS35L45_ASP_CONTROL3, CS35L45_ASP_DOUT_HIZ_CTRL_MASK, 3);

	return ret ?: vi_check(cs, CS35L45_ASP_ENABLES1, VI_TX_MASK, 0);
}

static int vi_slots(struct snd_soc_dai *dai, unsigned int mask)
{
	struct cs35l45_private *cs = snd_soc_component_get_drvdata(dai->component);
	const char *side = dai->component->name_prefix;
	unsigned int selected = READ_ONCE(vi_side);
	int ret;

	if (!side || (strcmp(side, "L") && strcmp(side, "R")) ||
	    mask != BIT(!strcmp(side, "R")) || (selected != 1 && selected != 2))
		return -EPERM;

	ret = vi_idle(cs);
	if (ret || mask != selected)
		return ret;
	ret = vi_check(cs, CS35L45_ASPTX1_INPUT, CS35L45_PCM_SRC_MASK, CS35L45_PCM_SRC_VMON);
	if (ret)
		return ret;
	ret = vi_check(cs, CS35L45_ASPTX2_INPUT, CS35L45_PCM_SRC_MASK, CS35L45_PCM_SRC_IMON);
	if (ret)
		return ret;
	ret = regmap_write_bits(cs->regmap, CS35L45_ASP_FRAME_CONTROL1,
				VI_SLOTS, BIT(CS35L45_ASP_TX2_SLOT_SHIFT));
	return ret ?: vi_check(cs, CS35L45_ASP_FRAME_CONTROL1, VI_SLOTS,
			       BIT(CS35L45_ASP_TX2_SLOT_SHIFT));
}

/* Called with vi_mutex held. A bus failure permanently blocks further tests. */
static int vi_release(struct cs35l45_private *cs)
{
	int ret = regmap_write_bits(cs->regmap, CS35L45_ASP_ENABLES1, VI_TX_MASK, 0);

	if (ret || vi_idle(cs)) {
		vi_fault = true;
		return -EIO;
	}
	vi_owner = NULL;
	dev_info(cs->dev, "feedback VI idle verified\n");
	return 0;
}

static int vi_prepare(struct snd_pcm_substream *substream, struct snd_soc_dai *dai)
{
	struct cs35l45_private *cs = snd_soc_component_get_drvdata(dai->component);
	const char *name = dai->component->name_prefix;
	unsigned int mask;
	int ret;

	if (substream->stream != SNDRV_PCM_STREAM_CAPTURE)
		return 0;
	guard(mutex)(&vi_mutex);
	if (vi_fault || !name)
		return -EIO;
	mask = !strcmp(name, "L") ? 1 : !strcmp(name, "R") ? 2 : 0;
	if (!mask || !READ_ONCE(vi_side))
		return -EPERM;
	if (READ_ONCE(vi_side) != mask)
		return vi_idle(cs);
	if (vi_owner)
		return -EBUSY;
	ret = vi_slots(dai, mask);
	if (ret || READ_ONCE(vi_side) != mask)
		return ret ?: -EPERM;
	vi_owner = cs;
	ret = regmap_write_bits(cs->regmap, CS35L45_ASP_ENABLES1, VI_TX_MASK, 3);
	if (ret || vi_check(cs, CS35L45_ASP_ENABLES1, VI_TX_MASK, 3)) {
		vi_fault = true;
		vi_release(cs);
		return -EIO;
	}
	dev_info(cs->dev, "feedback VI slots verified\n");
	return 0;
}

static int vi_free(struct snd_pcm_substream *substream, struct snd_soc_dai *dai)
{
	struct cs35l45_private *cs = snd_soc_component_get_drvdata(dai->component);

	if (substream->stream != SNDRV_PCM_STREAM_CAPTURE)
		return 0;
	guard(mutex)(&vi_mutex);
	if (vi_owner == cs)
		return vi_release(cs);
	return vi_idle(cs);
}
