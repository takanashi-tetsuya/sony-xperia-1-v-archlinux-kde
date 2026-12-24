// SPDX-License-Identifier: MIT
#pragma once
#define _GNU_SOURCE
#include <errno.h>
#include <dirent.h>
#include <fcntl.h>
#include <poll.h>
#include <pwd.h>
#include <security/pam_appl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <systemd/sd-bus.h>
#include <systemd/sd-login.h>
#include <unistd.h>
#include "services/fingerprint/gatekeeper/gatekeeper-backend.h"

#define RECORD "/var/lib/pdx234-gatekeeper/enrollment"
#define GK "/run/gatekeeper/worker.sock"
#define CHALLENGE "/run/fingerprint-enroll/enroll.sock"
#define USER "xperia"
_Static_assert(__BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__, "wire endian");
static int transfer(int fd,void *buf,size_t n,int out) {
    uint8_t *b=buf;
    while(n){
        ssize_t k=out?send(fd,b,n,MSG_NOSIGNAL):recv(fd,b,n,0);
        if(k<0 && errno==EINTR) continue;
        if(k<=0) return -1;
        n-=k; b+=k;
    }
    return 0;
}
static int peer(int fd,uid_t uid,pid_t *pid) {
    struct ucred c;
    socklen_t n=sizeof c;
    if(getsockopt(fd,SOL_SOCKET,SO_PEERCRED,&c,&n) || n!=sizeof c || c.uid!=uid || c.pid<=0) return 0;
    if(pid) *pid=c.pid;
    return 1;
}
// At early boot logind may still report LockedHint=no after the greeter starts.
// On this single-seat device, refuse enrollment while KDE's greeter is present.
static int greeter_absent(void) {
    DIR *d=opendir("/proc");
    if(!d) return 0;
    int ok=0;
    for(;;) {
        errno=0;
        struct dirent *e=readdir(d);
        if(!e) {ok=!errno;break;}
        if(e->d_name[0]<'0'||e->d_name[0]>'9') continue;
        char path[64],name[32];
        if(snprintf(path,sizeof path,"%s/comm",e->d_name)>=(int)sizeof path) break;
        int f=openat(dirfd(d),path,O_RDONLY|O_CLOEXEC);
        if(f<0) {if(errno==ENOENT || errno==ESRCH) continue;break;}
        ssize_t n=read(f,name,sizeof name);
        int err=errno;
        close(f);
        if(n<0 && err!=ESRCH && err!=ENOENT) break;
        if(n>=15 && !memcmp(name,"kscreenlocker_g",15)) break;
    }
    closedir(d);
    return ok;
}
static int local(uid_t uid) {
    char *session=NULL;
    uid_t owner;
    int ok=0,locked=1;
    sd_bus *bus=NULL;
    sd_bus_message *m=NULL;
    const char *path=NULL;
    if(sd_seat_get_active("seat0",&session,&owner)<0 || owner!=uid ||
       sd_session_is_remote(session)!=0 || sd_session_is_active(session)!=1) goto done;
    if(sd_bus_open_system(&bus)<0 ||
       sd_bus_call_method(bus,"org.freedesktop.login1","/org/freedesktop/login1",
          "org.freedesktop.login1.Manager","GetSession",NULL,&m,"s",session)<0 ||
       sd_bus_message_read(m,"o",&path)<=0 ||
       sd_bus_get_property_trivial(bus,"org.freedesktop.login1",path,
          "org.freedesktop.login1.Session","LockedHint",NULL,'b',&locked)<0) goto done;
    ok=!locked && greeter_absent();
done:
    free(session); sd_bus_message_unref(m); sd_bus_unref(bus);
    return ok;
}
static int conv(int n,const struct pam_message **msg,struct pam_response **reply,void *pw) {
    if(n!=1 || msg[0]->msg_style!=PAM_PROMPT_ECHO_OFF) return PAM_CONV_ERR;
    *reply=calloc(1,sizeof **reply);
    if(!*reply) return PAM_BUF_ERR;
    if(!((*reply)->resp=strdup(pw))) {free(*reply);*reply=NULL;return PAM_BUF_ERR;}
    return PAM_SUCCESS;
}
static int confirm(char *pw) {
    struct pam_conv pc={conv,pw};
    pam_handle_t *p=NULL;
    int r=pam_start("kde",USER,&pc,&p);
    if(r!=PAM_SUCCESS) return 0;
    r=pam_authenticate(p,PAM_DISALLOW_NULL_AUTHTOK|PAM_SILENT);
    if(r==PAM_SUCCESS) r=pam_acct_mgmt(p,PAM_SILENT);
    pam_end(p,r);
    return r==PAM_SUCCESS;
}
