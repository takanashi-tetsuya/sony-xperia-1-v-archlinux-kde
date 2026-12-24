// SPDX-License-Identifier: LGPL-2.1-or-later
// One request on the local KWin connection. No input injection or lock API.
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <unistd.h>
#include <wayland-client.h>
#include "dpms-client.h"

struct panel {
    struct org_kde_kwin_dpms_manager *manager;
    struct wl_output *internal;
    bool supported, received, on;
};

static void output_name(void *data, struct wl_output *output, const char *name)
{
    struct panel *p = data;
    if (!strcmp(name, "DSI-1"))
        p->internal = output;
}

static void geometry(void *d, struct wl_output *o, int x, int y, int w, int h,
                     int subpixel, const char *make, const char *model, int transform) {}
static void mode(void *d, struct wl_output *o, uint32_t flags, int w, int h, int rate) {}
static void done(void *d, struct wl_output *o) {}
static void scale(void *d, struct wl_output *o, int factor) {}
static void description(void *d, struct wl_output *o, const char *name) {}
static const struct wl_output_listener outputs = {
    .geometry = geometry, .mode = mode, .done = done, .scale = scale,
    .name = output_name, .description = description,
};

static void bind_global(void *data, struct wl_registry *registry, uint32_t id,
                        const char *interface, uint32_t version)
{
    struct panel *p = data;
    if (!strcmp(interface, wl_output_interface.name) && version >= 4) {
        struct wl_output *output = wl_registry_bind(registry, id, &wl_output_interface, 4);
        wl_output_add_listener(output, &outputs, p);
    } else if (!strcmp(interface, org_kde_kwin_dpms_manager_interface.name)) {
        p->manager = wl_registry_bind(registry, id, &org_kde_kwin_dpms_manager_interface, 1);
    }
}

static void removed(void *d, struct wl_registry *r, uint32_t id) {}
static const struct wl_registry_listener globals = {
    .global = bind_global, .global_remove = removed,
};

static void supported(void *data, struct org_kde_kwin_dpms *dpms, uint32_t value)
{
    ((struct panel *)data)->supported = value;
}

static void power(void *data, struct org_kde_kwin_dpms *dpms, uint32_t value)
{
    struct panel *p = data;
    p->received = true;
    p->on = value == ORG_KDE_KWIN_DPMS_MODE_ON;
}

static void complete(void *data, struct org_kde_kwin_dpms *dpms) {}
static const struct org_kde_kwin_dpms_listener events = {
    .supported = supported, .mode = power, .done = complete,
};

int main(void)
{
    struct panel p = {0};
    alarm(3);
    struct wl_display *display = wl_display_connect(NULL);
    if (!display)
        return 10;
    struct wl_registry *registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &globals, &p);
    if (wl_display_roundtrip(display) < 0 || wl_display_roundtrip(display) < 0)
        return 11;
    if (!p.manager)
        return 12;
    if (!p.internal)
        return 13;
    struct org_kde_kwin_dpms *dpms = org_kde_kwin_dpms_manager_get(p.manager, p.internal);
    org_kde_kwin_dpms_add_listener(dpms, &events, &p);
    if (wl_display_roundtrip(display) < 0 || !p.received)
        return 14;
    if (!p.supported)
        return 15;
    if (!p.on) {
        org_kde_kwin_dpms_set(dpms, ORG_KDE_KWIN_DPMS_MODE_ON);
        while (!p.on)
            if (wl_display_dispatch(display) < 0)
                return 16;
    }
    org_kde_kwin_dpms_release(dpms);
    wl_display_disconnect(display);
    return 0;
}
