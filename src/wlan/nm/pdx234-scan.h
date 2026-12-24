/* SPDX-License-Identifier: GPL-2.0-or-later */
#pragma once
#include <glib-object.h>

/* One owner per device. No SSID, peer address, credential or persistent entry. */
typedef struct {
    guint  mhz;
    gint64 until;
} Pdx234Hint;

#define PDX234_KEY "pdx234-scan-hint"

static inline gboolean
pdx234_save(GObject *device, guint mhz)
{
    Pdx234Hint *hint;

    g_object_set_data(device, PDX234_KEY, NULL);
    if (mhz < 2412 || mhz > 2472 || (mhz - 2412) % 5)
        return FALSE;
    hint = g_new0(Pdx234Hint, 1);
    hint->mhz = mhz;
    g_object_set_data_full(device, PDX234_KEY, hint, g_free);
    return TRUE;
}

static inline void
pdx234_arm(GObject *device, gint64 now)
{
    Pdx234Hint *hint = g_object_get_data(device, PDX234_KEY);

    if (hint && !hint->until)
        hint->until = now + 5 * G_USEC_PER_SEC;
}

static inline gboolean
pdx234_consume(GObject *device, gint64 now, gboolean idle,
               GBytes *const *ssids, guint n_ssids, GVariantBuilder *options)
{
    Pdx234Hint *hint = g_object_get_data(device, PDX234_KEY);
    guint mhz;
    GVariantBuilder channels;

    if (!hint || !hint->until)
        return FALSE;
    mhz = idle && now < hint->until ? hint->mhz : 0;
    /* Consume before dispatch, even on a rejected, directed or failed scan.
     * A missing AP thus leaves the next scan entirely to NM. */
    g_object_set_data(device, PDX234_KEY, NULL);
    if (!mhz || n_ssids > 1 || (n_ssids && g_bytes_get_size(ssids[0]) != 0))
        return FALSE;
    g_variant_builder_init(&channels, G_VARIANT_TYPE("a(uu)"));
    g_variant_builder_add(&channels, "(uu)", mhz, 0u);
    g_variant_builder_add(options, "{sv}", "Channels", g_variant_builder_end(&channels));
    return TRUE;
}

/* Reprobe replaces the NMDevice. Keep just one frequency on the manager
 * for this PCI slot only, and only in the timer bench. */
static inline gboolean
pdx234_slot(const char *iface)
{
    char path[128];

    if (!iface || !iface[0] || strlen(iface) >= 16 || strchr(iface, '/')
        || iface[0] == '.')
        return FALSE;
    g_snprintf(path, sizeof(path),
               "/sys/bus/pci/drivers/ath12k_wifi7_pci/0000:01:00.0/net/%s/phy80211", iface);
    return g_file_test(path, G_FILE_TEST_IS_DIR);
}
