// SPDX-License-Identifier: MIT
// Translate the phone's screen-relative orientation for KWin.
#include <systemd/sd-bus.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#define DEST "org.steinerd"
#define SRC "/org/steinerd"
#define SENSOR "org.steinerd.Sensors1"
#define API "net.hadess.SensorProxy"
#define OBJ "/net/hadess/SensorProxy"
static sd_bus *bus;
static sd_bus_track *clients;
static int claimed, available;
static char orientation[20]="undefined";
static int refresh(void) {
    int has=0;
    char *o=NULL;
    int r=sd_bus_get_property_trivial(bus,DEST,SRC,SENSOR,"HasOrientation",NULL,'b',&has);
    if (r<0) return r;
    if (has!=available) {
        available=has;
        sd_bus_emit_properties_changed(bus,OBJ,API,"HasAccelerometer",NULL);
    }
    r=sd_bus_get_property_string(bus,DEST,SRC,SENSOR,"Orientation",NULL,&o);
    if (r<0) return r;
    if (strcmp(o,orientation) && (!strcmp(o,"normal") || !strcmp(o,"left-up") ||
        !strcmp(o,"right-up") || !strcmp(o,"bottom-up") || !strcmp(o,"undefined"))) {
        snprintf(orientation,sizeof orientation,"%s",o);
        sd_bus_emit_properties_changed(bus,OBJ,API,"AccelerometerOrientation",NULL);
    }
    free(o);
    return 0;
}
static int changed(sd_bus_message *m,void *data,sd_bus_error *e) {
    const char *iface,*key;
    if (sd_bus_message_read(m,"s",&iface)<=0 || strcmp(iface,SENSOR)) return 0;
    if (sd_bus_message_enter_container(m,'a',"{sv}")<=0) return 0;
    while (sd_bus_message_enter_container(m,'e',"sv")>0) {
        if (sd_bus_message_read(m,"s",&key)<=0) break;
        if (!strcmp(key,"Orientation") || !strcmp(key,"HasOrientation")) return refresh();
        if (sd_bus_message_skip(m,"v")<0 || sd_bus_message_exit_container(m)<0) break;
    }
    return 0;
}
static int idle(sd_bus_track *t,void *data) {
    if (claimed && !sd_bus_track_count(t)) {
        sd_bus_call_method(bus,DEST,SRC,SENSOR,"Release",NULL,NULL,"s","orientation");
        claimed=0;
    }
    return 1;
}
static int claim(sd_bus_message *m,void *data,sd_bus_error *e) {
    int r=sd_bus_track_add_sender(clients,m);
    if (r<0) return r;
    if (!claimed) {
        r=sd_bus_call_method(bus,DEST,SRC,SENSOR,"Claim",e,NULL,"s","orientation");
        if (r<0) { sd_bus_track_remove_sender(clients,m); return r; }
        claimed=1;
        refresh();
    }
    return sd_bus_reply_method_return(m,"");
}
static int release(sd_bus_message *m,void *data,sd_bus_error *e) {
    sd_bus_track_remove_sender(clients,m);
    return sd_bus_reply_method_return(m,"");
}
static int get(sd_bus *b,const char *p,const char *i,const char *k,sd_bus_message *reply,void *user,sd_bus_error *err) {
    if (!strcmp(k,"AccelerometerOrientation")) return sd_bus_message_append(reply,"s",orientation);
    return sd_bus_message_append(reply,"b",!strcmp(k,"HasAccelerometer") && available);
}
static const sd_bus_vtable api[]={
    SD_BUS_VTABLE_START(0),
    SD_BUS_METHOD("ClaimAccelerometer","","",claim,SD_BUS_VTABLE_UNPRIVILEGED),
    SD_BUS_METHOD("ReleaseAccelerometer","","",release,SD_BUS_VTABLE_UNPRIVILEGED),
    SD_BUS_PROPERTY("HasAccelerometer","b",get,0,SD_BUS_VTABLE_PROPERTY_EMITS_CHANGE),
    SD_BUS_PROPERTY("AccelerometerOrientation","s",get,0,SD_BUS_VTABLE_PROPERTY_EMITS_CHANGE),
    SD_BUS_PROPERTY("HasAmbientLight","b",get,0,SD_BUS_VTABLE_PROPERTY_CONST),
    SD_BUS_PROPERTY("HasProximity","b",get,0,SD_BUS_VTABLE_PROPERTY_CONST),
    SD_BUS_PROPERTY("HasCompass","b",get,0,SD_BUS_VTABLE_PROPERTY_CONST),
    SD_BUS_VTABLE_END
};
#define CHECK(x) do { int res=(x); if (res<0) { fprintf(stderr,"sensor line %d: %s\n",__LINE__,strerror(-res));return 1;} } while(0)
int main(void) {
    CHECK(sd_bus_default_system(&bus));
    CHECK(sd_bus_set_method_call_timeout(bus,3000000));
    CHECK(sd_bus_add_object_vtable(bus,NULL,OBJ,API,api,NULL));
    CHECK(sd_bus_track_new(bus,&clients,idle,NULL));
    CHECK(sd_bus_match_signal(bus,NULL,DEST,SRC,"org.freedesktop.DBus.Properties","PropertiesChanged",changed,NULL));
    CHECK(refresh());
    CHECK(sd_bus_request_name(bus,API,0));
    for (;;) {
        int r=sd_bus_process(bus,NULL);
        if (r<0) return 1;
        if (!r) CHECK(sd_bus_wait(bus,UINT64_MAX));
    }
}
