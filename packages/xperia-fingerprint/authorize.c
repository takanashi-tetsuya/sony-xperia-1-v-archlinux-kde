// SPDX-License-Identifier: MIT
// One local KDE enrollment. Never handle unlock, PIN reset or a raw fingerprint.
#include "local.h"
#include <sys/xattr.h>
#include <grp.h>
#include <sys/wait.h>
#include "dialog-wire.h"
static uint32_t u32(const void *p) {uint32_t v; memcpy(&v,p,4); return v;}
static uint64_t u64(const void *p) {uint64_t v; memcpy(&v,p,8); return v;}
static void put32(void *p,uint32_t v) {memcpy(p,&v,4);}
static void put64(void *p,uint64_t v) {memcpy(p,&v,8);}
struct material {
    char password[INPUT_MAX+1],previous[INPUT_MAX+1];
    int unified;
    uint8_t record[20+GATEKEEPER_HANDLE_MAX+1],token[69];
    uint8_t payload[GATEKEEPER_HANDLE_MAX];
};
static struct material sec;
static int record(void) {
    int fd=open(RECORD,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if(fd<0) return errno==ENOENT?0:-1;
    struct stat s;
    int ok=!fstat(fd,&s) && S_ISREG(s.st_mode) && s.st_uid==0 && !(s.st_mode&077);
    ssize_t n=ok?read(fd,sec.record,sizeof sec.record):-1;
    char flag[2];
    ssize_t marked=fgetxattr(fd,"user.xperia.kde",flag,sizeof flag);
    int missing=marked<0 && errno==ENODATA;
    close(fd);
    sec.unified=marked==1 && flag[0]=='1';
    if(!missing && !sec.unified) return -1;
    if(n<=20 || n>20+GATEKEEPER_HANDLE_MAX || memcmp(sec.record,"NXGS1\0\0\0",8)
       || !u64(sec.record+8) || u32(sec.record+16)!=n-20) return -1;
    return 1;
}
static int valid(const uint8_t *q) {
    return !memcmp(q,"NXEA1\0\0\0",8) && u64(q+8) &&
        u32(q+16)==GATEKEEPER_NATIVE_UID && u32(q+20)==0;
}
static int token_ok(const uint8_t *t,uint64_t challenge,uint64_t sid) {
    return !t[0] && challenge && sid && u64(t+1)==challenge && u64(t+9)==sid
           && !memcmp(t+25,"\0\0\0\1",4);
}
// Gatekeeper verifies the password. The signed result goes only to the real ET617 worker.
static int exchange(int fd,unsigned op,uint64_t challenge) {
    uint8_t req[48]={"NXGK1"},resp[40];
    if(op<1 || op>3 || (op==3)!=(challenge!=0)) return -1;
    unsigned h=op==1?0:u32(sec.record+16);
    uint64_t sid=op==1?0:u64(sec.record+8);
    const char *old=op==2?sec.previous:sec.password;
    unsigned prev=op==1?0:strlen(old),next=op==3?0:strlen(sec.password);
    if(!sec.password[0] || (op==2 && !prev) || h>GATEKEEPER_HANDLE_MAX ||
       (op!=1 && (!sid || !h))) return -1;
    put32(req+8,op); put64(req+16,challenge);put64(req+24,sid);
    put32(req+32,h);put32(req+36,prev);put32(req+40,next);
    if(transfer(fd,req,sizeof req,1) || transfer(fd,sec.record+20,h,1) ||
       transfer(fd,(void*)old,prev,1) || transfer(fd,sec.password,next,1) ||
       transfer(fd,resp,sizeof resp,0) ||
       memcmp(resp,"NXGR1\0\0\0",8) || u32(resp+20)!=GATEKEEPER_NATIVE_UID || u32(resp+36)) return -1;
    if(u32(resp+8) || u32(resp+16)) return u32(resp+16)?-EAGAIN:-1;
    unsigned n=u32(resp+32);
    if(!n || n>sizeof sec.payload || !u64(resp+24)) return -1;
    if(op!=3) {
        if(op==2 && u64(resp+24)!=sid) return -1;
        if(transfer(fd,sec.payload,n,0) || record()!=1 || !sec.unified || u64(sec.record+8)!=u64(resp+24)
            || u32(sec.record+16)!=n || memcmp(sec.payload,sec.record+20,n)) return -1;
    } else if(n!=sizeof sec.token || u64(resp+24)!=sid ||
        transfer(fd,sec.token,n,0) || !token_ok(sec.token,challenge,sid)) return -1;
    return 0;
}
static int gatekeeper(unsigned op,uint64_t challenge) {
    int fd=socket(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0),r=-1;
    struct sockaddr_un addr={.sun_family=AF_UNIX,.sun_path=GK};
    if(fd>=0 && !connect(fd,(void*)&addr,sizeof addr) && peer(fd,0,NULL)) r=exchange(fd,op,challenge);
    if(fd>=0) close(fd);
    return r;
}
static int worker(int fd) {
    pid_t pid;
    if(!peer(fd,0,&pid)) return 0;
    char proc[64];
    snprintf(proc,sizeof proc,"/proc/%d/exe",pid);
    struct stat actual,expected;
    return !stat(proc,&actual) && !stat("egis-qtee-worker",&expected) &&
        actual.st_ino==expected.st_ino && actual.st_dev==expected.st_dev && !expected.st_uid && !(expected.st_mode&022);
}
// Only the sensor process can initiate an exchange. Its connection is also
// the cancellation channel. Never pass its fd or the hardware handle to Qt.
static int connected(void) {
    struct pollfd w={0,POLLIN,0};
    return poll(&w,1,0)==0;
}
static int request(int fd,enum setup mode) {
    struct input_lengths h;
    uint8_t msg=mode;
    if(transfer(fd,&msg,1,1) || transfer(fd,&h,sizeof h,0) ||
       !h.current || h.current>INPUT_MAX || h.previous>INPUT_MAX ||
       (mode==FRESH && h.previous) || (mode==LEGACY && !h.previous)) return -1;
    if(transfer(fd,sec.password,h.current,0) || transfer(fd,sec.previous,h.previous,0) ||
       memchr(sec.password,0,h.current) || memchr(sec.previous,0,h.previous)) return -1;
    return mode==FRESH?1:h.previous?2:3;
}
static void prompt(int fd,uid_t uid,gid_t gid,pid_t owner) {
    if(dup2(fd,0)<0 || close_range(3,~0U,0) ||
       setgroups(0,NULL) || setresgid(gid,gid,gid) || setresuid(uid,uid,uid) ||
       prctl(PR_SET_PDEATHSIG,SIGKILL) || getppid()!=owner || !getuid()) _exit(125);
    char runtime[64],wayland[96],bus[100];
    snprintf(runtime,sizeof runtime,"XDG_RUNTIME_DIR=/run/user/%u",uid);
    snprintf(bus,sizeof bus,"DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/%u/bus",uid);
    struct stat st;
    if(lstat(runtime+16,&st) || !S_ISDIR(st.st_mode) || st.st_uid!=uid || (st.st_mode&077)) _exit(125);
    int found=0;
    for(int i=0;i<10;i++) {
        char path[64];
        snprintf(path,sizeof path,"/run/user/%u/wayland-%d",uid,i);
        if(!lstat(path,&st) && S_ISSOCK(st.st_mode) && st.st_uid==uid) {
            snprintf(wayland,sizeof wayland,"WAYLAND_DISPLAY=wayland-%d",i);
            found++;
        }
    }
    if(found!=1) _exit(125);
    char *const env[]={runtime,bus,wayland,"USER=" USER,"HOME=/nonexistent","LANG=C.UTF-8",
        "QT_QPA_PLATFORM=wayland","QT_WAYLAND_CLIENT_BUFFER_INTEGRATION=shm","QT_QUICK_BACKEND=software","XDG_CURRENT_DESKTOP=KDE",
        "PATH=/usr/bin",NULL};
    char *const args[]={"kde-enroll-auth",NULL};
    execve("./kde-enroll-auth",args,env);
    _exit(125);
}
static int activate(uid_t uid,int fd,enum setup mode,uint64_t challenge) {
    int op=request(fd,mode);
    if(op<1 || !connected() || !local(uid) || !confirm(sec.password) ||
       !connected() || !local(uid)) return -1;
    // Credentials can only be created or updated after explicit confirmation.
    // Gatekeeper requires the old credential and preserves the SID on updates.
    if(op!=3 && gatekeeper(op,0)) return -1;
    if(!connected() || !local(uid) || gatekeeper(3,challenge)) return -1;
    return local(uid) && connected()?0:-1;
}
static int run(void) {
    uint8_t q[24],answer[16]={"NXER1"};
    if(!worker(0) || transfer(0,q,sizeof q,0) || !valid(q)) return 1;
    struct passwd *pw=getpwnam(USER);
    if(!pw || pw->pw_uid<1000 || !pw->pw_gid) return 1;
    uid_t uid=pw->pw_uid;
    gid_t gid=pw->pw_gid;
    if(!local(uid) || !connected()) return 1;
    int exists=record(),pair[2];
    if(exists<0 || socketpair(AF_UNIX,SOCK_STREAM|SOCK_CLOEXEC,0,pair)) return 1;
    enum setup mode=!exists?FRESH:sec.unified?LINKED:LEGACY;
    pid_t owner=getpid(),pid=fork();
    if(pid<0)return 1;
    if(!pid)prompt(pair[1],uid,gid,owner);
    close(pair[1]);
    struct pollfd f[2]={{0,POLLIN,0},{pair[0],POLLIN,0}};
    int ok=0;
    // Cancel the dialog on worker exit, screen lock or session change.
    for(int i=0;i<140;i++) {
        int n=poll(f,2,500);
        if(n<0 || f[0].revents || !local(uid))break;
        if(!n)continue;
        if(f[1].revents&POLLIN)ok=activate(uid,pair[0],mode,u64(q+8))==0;
        break;
    }
    close(pair[0]);
    kill(pid,SIGKILL);
    while(waitpid(pid,NULL,0)<0 && errno==EINTR){}
    if(!ok || !connected() || !local(uid))return 1;
    return transfer(0,answer,sizeof answer,1) || transfer(0,sec.token,sizeof sec.token,1);
}
int main(void) {
    umask(0077);
    if(getuid() || prctl(PR_SET_DUMPABLE,0) || mlock(&sec,sizeof sec))return 1;
    alarm(92);
    int result=run();
    explicit_bzero(&sec,sizeof sec);
    return result;
}
