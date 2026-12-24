// Test the local enrollment wire format using a synthetic peer, without PAM or TEE.
#define main server_main
#include "authorize.c"
#undef main
#include <assert.h>
#include <sys/wait.h>
static int simulate(int fault) {
    memset(&sec,0,sizeof sec);
    memcpy(sec.record,"NXGS1",5);
    put64(sec.record+8,7);put32(sec.record+16,1);sec.record[20]=17;
    strcpy(sec.password,"fixture");
    int pair[2];assert(!socketpair(AF_UNIX,SOCK_STREAM,0,pair));
    pid_t child=fork();assert(child>=0);
    if(!child){
        close(pair[0]);int fd=pair[1];
        uint8_t req[56];
        assert(!transfer(fd,req,56,0));
        assert(!memcmp(req,"NXGK1\0\0\0",8) && u32(req+8)==3 && u64(req+16)==9 && u64(req+24)==7);
        assert(u32(req+32)==1 && u32(req+36)==7 && !u32(req+40) && !memcmp(req+48,"\021fixture",8));
        uint8_t answer[109]={"NXGR1"};
        put32(answer+20,941003);put64(answer+24,7);put32(answer+32,69);
        put64(answer+41,9);put64(answer+49,7);answer[68]=1;
        switch(fault){
            case 1:answer[0]=0;break;
            case 2:answer[20]++;break;
            case 3:answer[24]++;break;
            case 4:answer[41]++;break;
            case 5:answer[49]++;break;
            case 6:answer[68]=0;break;
            case 7:put32(answer+16,30000);break;
            case 8:answer[32]--;break;
            case 9:answer[8]++;break;
        }
        assert(!transfer(fd,answer,fault==10?55:sizeof answer,1));
        _exit(0);
    }
    close(pair[1]);
    int r=exchange(pair[0],3,9);close(pair[0]);
    int st;assert(waitpid(child,&st,0)==child && st==0);
    return r;
}
static void check_update(unsigned op) {
    memset(&sec,0,sizeof sec);
    strcpy(sec.password,"new-test-value");
    strcpy(sec.previous,"old-test");
    put64(sec.record+8,123);put32(sec.record+16,1);sec.record[20]=42;
    int pair[2];assert(!socketpair(AF_UNIX,SOCK_STREAM,0,pair));
    uint8_t response[40]={"NXGR1"};
    put32(response+20,941003);put32(response+16,3000);
    assert(!transfer(pair[1],response,sizeof response,1));
    assert(exchange(pair[0],op,0)==-EAGAIN);
    uint8_t req[71];
    assert(!transfer(pair[1],req,op==2?71:62,0));
    assert(u32(req+8)==op && !u64(req+16) && u32(req+40)==14);
    if(op==2) assert(u64(req+24)==123 && u32(req+32)==1 && u32(req+36)==8 &&
            req[48]==42 && !memcmp(req+49,"old-testnew-test-value",22));
    else assert(!u64(req+24) && !u32(req+32) && !u32(req+36) && !memcmp(req+48,"new-test-value",14));
    close(pair[0]);close(pair[1]);
}
static int input_test(enum setup mode,unsigned n,unsigned old,int truncate) {
    memset(&sec,0,sizeof sec);
    int pair[2];assert(!socketpair(AF_UNIX,SOCK_STREAM,0,pair));
    struct input_lengths h={n,old};
    char vals[INPUT_MAX*2+2];memset(vals,'x',sizeof vals);
    assert(!transfer(pair[1],&h,sizeof h,1));
    if(truncate==2)vals[0]=0;
    assert(!transfer(pair[1],vals,n+old-(truncate==1),1));
    shutdown(pair[1],SHUT_WR);
    int ret=request(pair[0],mode);
    uint8_t marker;
    assert(!transfer(pair[1],&marker,1,0) && marker==mode);
    close(pair[0]);close(pair[1]);
    return ret;
}
int main(void) {
    assert(input_test(FRESH,6,0,0)==1);
    assert(input_test(LEGACY,6,8,0)==2);
    assert(input_test(LINKED,INPUT_MAX,0,0)==3);
    assert(input_test(LINKED,10,7,0)==2);
    assert(input_test(LEGACY,8,0,0)<0);
    assert(input_test(FRESH,6,7,0)<0);
    assert(input_test(LINKED,0,0,0)<0);
    assert(input_test(LINKED,INPUT_MAX+1,0,0)<0);
    assert(input_test(LINKED,8,7,1)<0);
    assert(input_test(LINKED,8,0,2)<0);
    puts("KDE input modes, invalid update, length, NUL and cancellation tests passed");
    check_update(1);check_update(2);
    uint8_t q[24]={"NXEA1"};
    put32(q+16,GATEKEEPER_NATIVE_UID);
    assert(!valid(q));put64(q+8,9);assert(valid(q));
    q[20]=1;assert(!valid(q));q[20]=0;q[16]++;assert(!valid(q));
    for(int i=0;i<=10;i++) {
        int r=simulate(i);
        assert((r==0)==(i==0));
        assert((r==-EAGAIN)==(i==7));
    }
    puts("Authorization framing, binding, throttle and short reply tests passed");
}
