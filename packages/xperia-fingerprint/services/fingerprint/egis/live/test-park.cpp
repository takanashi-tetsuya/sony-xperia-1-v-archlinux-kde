// SPDX-License-Identifier: LGPL-2.1-or-later
// Host-only tests of the sleep exchange. No hardware, PIN or biometric data.
#include <sys/ioctl.h>
#include <cassert>
#include <vector>
static int mock_ioctl(int, unsigned long);
#define ioctl mock_ioctl
#define main worker_main
#include "worker.cpp"
#undef main
#undef ioctl
volatile sig_atomic_t worker_stopping;
static std::vector<unsigned long> steps;
static int fail_at, waits;
static int mock_ioctl(int fd, unsigned long cmd) {
    assert(fd==77);
    steps.push_back(cmd);
    return (int)steps.size()==fail_at ? -1 : 0;
}
extern "C" int egis_wait_irq(int fd,int cancel,int,uint32_t*) {
    assert(fd==77 && cancel==0);
    return ++waits==1 ? -ECANCELED : -EIO;
}
static void simulate(int fail, bool enrolling=false) {
    int ends[2];
    assert(!pipe(ends));
    assert(dup2(ends[0],0)==0);
    close(ends[0]);
    assert(write(ends[1],"suspend\nresume\n",15)==15);
    steps.clear(); waits=0; fail_at=fail;
    using namespace pdx;
    operation=enrolling?Operation::Enroll:Operation::Verify;
    int rc=waitContact(77,100);
    close(ends[1]);
    assert(rc==((enrolling || fail)?-ECANCELED:-EIO));
    if(enrolling) {assert(steps.empty());return;}
    assert(steps.size()==(fail==1?1u:2u));
    assert(steps[0]==TEE_FP_IOC_PARK);
    if(fail!=1)assert(steps[1]==TEE_FP_IOC_UNPARK);
    assert(waits==(fail?1:2));
}
int main(){simulate(0);simulate(1);simulate(2);simulate(0,true);}
