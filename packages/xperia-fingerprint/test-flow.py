"""Compile the shipped enrollment transaction against isolated synthetic peers."""
from pathlib import Path
import subprocess,tempfile
p=Path(__file__).resolve().parent
code=(p/'authorize.c').read_text()
flow=code[code.index('static int connected('):code.index('static void prompt(')]
flow+=code[code.index('static int activate('):code.index('static int run(')]
source=r'''
#include <assert.h>
#include <sys/socket.h>
#include <poll.h>
#include <unistd.h>
#include <stdint.h>
#include <string.h>
#include "dialog-wire.h"
static struct {char password[INPUT_MAX+1],previous[INPUT_MAX+1];} sec;
static int headless, step, reject, stop, actions, failgate;
static int transfer(int fd,void *buf,size_t n,int write) {
    if (!n) return 0;
    return write?send(fd,buf,n,MSG_NOSIGNAL)!=(ssize_t)n:recv(fd,buf,n,MSG_WAITALL)!=(ssize_t)n;
}
static int local(uid_t uid) {assert(uid==234);return ++step!=headless;}
static int confirm(char *value) {
    assert(!strcmp(value,"fixture"));
    if(stop)shutdown(0,SHUT_RDWR);
    return !reject;
}
static int gatekeeper(unsigned op,uint64_t challenge) {
    assert(challenge==(op==3?90:0));
    if(op==2)assert(!strcmp(sec.previous,"prev"));
    actions=actions*10+op;
    return op==(unsigned)failgate?-1:0;
}
''' + flow + r'''
static void test(enum setup mode, int old,int cancel,int expected,int allowed) {
    int worker[2],ui[2];
    memset(&sec,0,sizeof sec);
    assert(!socketpair(AF_UNIX,SOCK_STREAM,0,worker));
    assert(!socketpair(AF_UNIX,SOCK_STREAM,0,ui));
    assert(dup2(worker[0],0)==0);
    close(worker[0]);
    step=actions=0;
    if(cancel)shutdown(ui[1],SHUT_WR);
    else {
        struct input_lengths h={7,old?4:0};
        assert(!transfer(ui[1],&h,sizeof h,1));
        assert(!transfer(ui[1],"fixtureprev",old?11:7,1));
    }
    assert((activate(234,ui[0],mode,90)==0)==allowed);
    assert(actions==expected);
    close(worker[1]);close(ui[0]);close(ui[1]);
}
int main(void) {
    test(FRESH,0,0,13,1);test(LINKED,0,0,3,1);test(LEGACY,1,0,23,1);test(LINKED,1,0,23,1);
    test(LEGACY,0,0,0,0);test(LINKED,0,1,0,0);
    reject=1;test(LEGACY,1,0,0,0);reject=0;
    stop=1;test(LEGACY,1,0,0,0);stop=0;
    for(headless=1;headless<=4;headless++) test(LEGACY,1,0,headless<3?0:headless==3?2:23,0);
    headless=0;
    failgate=2;test(LEGACY,1,0,2,0);
    failgate=3;test(LINKED,0,0,3,0);
}
'''
with tempfile.TemporaryDirectory() as d:
    out=Path(d)/'transaction'
    subprocess.run(['gcc','-Wall','-Werror','-I',p,'-x','c','-','-o',out],input=source,text=True,check=True)
    subprocess.run([out],stdin=subprocess.DEVNULL,timeout=5,check=True)
print('14 synthetic enrollment transactions OK including session lock, cancellation, PAM and TEE failures')
