#!/usr/bin/env python3
"""Replay the two DWC3 sources, then drive their EP0 and mux code with synthetic events."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DRIVER = 'bsd/dev/marble_usb.c'
HEADER = 'bsd/dev/marble_usbmux.h'
PLATFORM = 'iokit/Kernel/arm/MarblePlatformExpert.cpp'
PATCH = ROOT / 'xnu/patches/0377-marble-usbmux.patch'
PREFERENCE = ROOT / 'xnu/patches/0378-marble-usb-preference.patch'
LINK = ROOT / 'xnu/patches/0379-marble-usb-link.patch'


def replay(folder, unified, source):
    def apply(patch, paths):
        cmd = ['git', 'apply', '-p1', *('--include=' + path for path in paths)]
        subprocess.run([*cmd, '--check', patch], cwd=folder, check=True)
        subprocess.run([*cmd, patch], cwd=folder, check=True)

    if unified:
        apply(ROOT / 'xnu/unified/marble-unified-20261211.patch', [DRIVER, PLATFORM])
        old = (folder / DRIVER).read_text()
        assert '#define EP_PTP_OUT      1 ' in old and 'ud_epcmd(EP_PTP_OUT, DEPCMD_SETEPCONFIG' in old
        apply(ROOT / 'xnu/marble-diag-2026-12-10/0377-unified-usb.patch', [DRIVER])
        apply(PATCH, [HEADER])
    else:
        for patch in sorted((ROOT / 'xnu/patches').glob('*.patch')):
            if patch.name <= PATCH.name and any(('+++ b/' + f).encode() in patch.read_bytes()
                                                for f in (DRIVER, PLATFORM)):
                apply(patch, [DRIVER, HEADER, PLATFORM])
    assert 'data[0] = 0x3b; data[1] = 0x7a; data[2] = 9;' in (folder / HEADER).read_text()
    apply(PREFERENCE, [HEADER])
    apply(LINK, [HEADER, PLATFORM])
    if source and unified:
        for path in [DRIVER, HEADER, PLATFORM]:
            subprocess.run(['diff', '-q', folder / path, source / path], check=True)
    driver = (folder / DRIVER).read_text()
    assert 'marble_usb_gadget_start(dwc, enabled == 3)' in driver
    assert 'if (!ud.mux) {\n\t\tud_if_create();' in driver
    assert 'ud_mux_pump_thread' not in driver
    assert 'umx_poll();' in driver and 'ud_log_thread' in driver
    return driver, (folder / HEADER).read_text()


def piece(text, start, end):
    pos = text.index(start)
    return text[pos:text.index(end, pos)]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', type=Path, help='compare with the unified dxb tree')
    args = ap.parse_args()
    if not __debug__:
        ap.error('requires assertions')
    for unified in [False, True]:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            driver, mux = replay(folder, unified, args.source)
            registry = piece((folder / PLATFORM).read_text(), 'class IOUSBDeviceInterface :',
                             '/*\n * Userland "slide to power off"')
            cxx = ['clang++', '-std=c++17', '-Wall', '-Wextra', '-Wformat=2', '-Werror', '-x', 'c++', '-']
            test = REGISTRY_STUB + registry + REGISTRY_TEST
            subprocess.run([*cxx, '-fsyntax-only'], input=test, text=True, check=True)
            subprocess.run([*cxx, '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                            '-o', folder / 'registry'], input=test, text=True, check=True)
            subprocess.run([folder / 'registry'], check=True, timeout=10)
            code = PRE + piece(driver, '#define GCTL ', 'static inline void\ndwc_wr(') + MOCK
            code += piece(driver, 'static int\nud_start_trb(', 'extern void marble_log_append(')
            code += mux + piece(driver, 'static void\nud_event(', 'static void\nud_thread(') + EXERCISE
            cc = ['clang', '-std=c11', '-Wall', '-Wextra', '-Wformat=2', '-Werror', '-x', 'c', '-']
            subprocess.run([*cc, '-fsyntax-only'], input=code, text=True, check=True)
            subprocess.run([*cc, '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                            '-o', folder / 'test'], input=code, text=True, check=True)
            subprocess.run([folder / 'test'], check=True, timeout=10)
            print('PASS', 'unified' if unified else 'standard', 'USB replay and event tests', flush=True)


REGISTRY_STUB = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#define OSDeclareDefaultStructors(T)
#define OSDefineMetaClassAndStructors(T, Base)
#define OSTypeAlloc(T) new T
#define OSSafeReleaseNULL(p) do { if (p) (p)->release(); (p)=nullptr; } while(0)
static const int kIOServiceSynchronous=1;
static unsigned registered, allocated, messages;
static bool rejectProperty, rejectStart, online;
class IOService {
public:
    const char *name=nullptr;
    IOService *parent=nullptr;
    bool function=false, active=false;
    IOService(){ ++allocated; }
    virtual ~IOService(){ --allocated; }
    static IOService *getPlatform(){ static IOService platform; return &platform; }
    bool init(){ return true; }
    void release(){ assert(!parent); delete this; }
    bool attach(IOService *p){ parent=p; return true; }
    void detach(IOService *p){ assert(p==parent); parent=nullptr; }
    bool start(IOService *p){ assert(parent==p); return !(rejectStart && p!=getPlatform()); }
    void stop(IOService *p){ assert(parent==p); }
    void setName(const char *n){ name=n; }
    bool setProperty(const char *key, const char *val){
        assert(!strcmp(key,"USBDeviceFunction") && !strcmp(val,"AppleUSBMux")); return function=true;
    }
    bool setProperty(const char *key, bool val){
        assert(!strcmp(key,"IsActive")); if(rejectProperty)return false; active=val; return true;
    }
    void registerService(int flags=0){
        if(!registered) {
            assert(flags==kIOServiceSynchronous && !strcmp(name,"IOUSBDeviceInterface"));
            assert(parent==getPlatform() && function && active);
        } else {
            assert(registered==1 && !flags && !strcmp(name,"AppleUSBDeviceMux"));
            assert(parent->function && parent->active); online=true;
        }
        ++registered;
    }
    int messageClients(uint32_t type,void *arg,uintptr_t size){
        assert(type==0xe3ff8201 && !size && registered==2 && !strcmp(name,"AppleUSBDeviceMux"));
        assert((uintptr_t)arg==parent->active && parent->active!=online);
        online=parent->active; ++messages; return messages==2 ? -7 : 0;
    }
};
'''

REGISTRY_TEST = r'''
int main(){
    int status;
    assert(marble_usb_mux_state(false,&status) && !status && !allocated);
    rejectStart=true;
    assert(!marble_usb_mux_state(true,&status) && status==-2 && allocated==1 && !registered);
    rejectStart=false; rejectProperty=true;
    assert(!marble_usb_mux_state(true,&status) && status==-2 && allocated==1 && !registered);
    rejectProperty=false;
    assert(marble_usb_mux_state(true,&status) && !status && online && registered==2 && !messages);
    rejectProperty=true;
    assert(!marble_usb_mux_state(false,&status) && status==-3 && online && !messages);
    rejectProperty=false;
    assert(marble_usb_mux_state(false,&status) && !status && !online && messages==1);
    assert(marble_usb_mux_state(true,&status) && status==-7 && online && messages==2 && allocated==3);
    puts("PASS 20H392 mux first-match scan, ordered boolean updates, edge notifications and cleanup");
}
'''

PRE = r'''
#include <assert.h>
#include <stdio.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <strings.h>
#include <errno.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <sys/uio.h>
typedef uintptr_t vm_offset_t;
typedef void *mbuf_t, *ifnet_t, *socket_t;
typedef int lck_mtx_t;
'''

MOCK = r'''
static _Alignas(128) uint8_t dma[UD_SIZE];
static uint32_t mask, caps=(16u<<12)|(8u<<18), address, configs, fifo, stops, arms, setupArms;
static uint32_t stalls, clearEp, failEp=99, opened, closed, sent, reply, pending, errorCode, shortSend;
static uint32_t lastEp, lastCtl, lastSize, txSize;
static char logText[32768];
static uint64_t position;
static unsigned edges, publishAttempts;
static bool online, failPublish;
bool marble_usb_mux_state(bool active, int *status) {
    ++publishAttempts; assert(active!=online);
    if(failPublish) { *status=-2; return false; }
    online=active; ++edges; *status=0; return true;
}
uint64_t marble_log_position(void) { return position; }
static int PE_parse_boot_argn(const char *key,void *out,int len) {
    assert(len==4);
    if (!strcmp(key,"marbletime")) *(uint32_t *)out=1797295231;
    else if (!strcmp(key,"marbleadspdelay")) *(uint32_t *)out=5400000;
    else {assert(!strcmp(key,"marblereboot")); *(uint32_t *)out=1;}
    return 1;
}
static void marble_log_append(const char *p, int n) {
    assert(n>0 && n<240 && p[n-1]=='\n' && strlen(logText)+(size_t)n<sizeof(logText));
    strncat(logText,p,(size_t)n);
}
static void delay(unsigned t) { assert(t==100); }
static void ud_sync(uint32_t off,uint32_t size) { assert(off+size<=UD_SIZE); }
static void dwc_wr(uint32_t reg,uint32_t value) {
    if(reg==DCFG)address=value;
    else { assert(reg==DALEPENA); mask=value; }
}
static uint32_t dwc_rd(uint32_t reg) {
    if(reg==DCFG)return address;
    if(reg==DSTS)return 0;
    if(reg==0xc14c)return caps;
    if(reg==DALEPENA)return mask;
    assert(reg==DEPCMD(6)||reg==DEPCMD(9)); return 4u<<16;
}
static int ud_epcmd(unsigned ep,uint32_t cmd,uint32_t p0,uint32_t p1,uint32_t p2) {
    assert(!p2);
    if(ep==failEp)return -1;
    if(cmd==DEPCMD_SETEPCONFIG) {
        assert((p1>>25)==ep);
        if(ep<2) {assert(!(p0&6));return 0;}
        assert(ep<16 && ((p0>>1)&3)==(ep==11 ? 3u : 2u));
        assert(((p0>>3)&2047)==(ep==11 ? 16u : 512u));
        assert(((p0>>17)&31)==((ep&1) ? ep/2 : 0));
        if(ep&1)fifo|=1u<<((p0>>17)&31);
        configs|=1u<<ep;
    } else if(cmd==DEPCMD_STARTTRANSFER) {
        assert(!p0 && p1+16<=sizeof(dma));
        const uint32_t *trb=(const uint32_t *)(dma+p1);
        lastEp=ep; lastCtl=trb[3]&0x3f0; lastSize=trb[2];
        assert((trb[3]&TRB_HWO) && trb[0]+trb[2]<=UD_SIZE);
        if(ep==6) { assert(p1==0x1400); arms++; }
        if(ep==9) { assert(p1==0x1500); txSize=trb[2]; }
        if(ep==0 && lastCtl==TRBCTL_SETUP)setupArms++;
    } else if(cmd==DEPCMD_SETSTALL) { if(!ep)stalls++; }
    else if(cmd==DEPCMD_CLEARSTALL)clearEp=ep;
    else if((cmd&15)==8) { assert((ep==6 || ep==9) && (cmd>>16)==4); stops++; }
    return 0;
}
static void lck_mtx_lock(lck_mtx_t *p) { (void)p; assert(false); }
static void lck_mtx_unlock(lck_mtx_t *p) { (void)p; assert(false); }
static void ud_tx_kick_locked(void) { assert(false); }
static void ud_rx_done(void) { assert(false); }
static void ud_setup(void) { assert(false); }
static int sock_socket(int domain,int type,int protocol,void *a,void *b,socket_t *out) {
    assert(domain==PF_INET && type==SOCK_STREAM && protocol==IPPROTO_TCP && !a && !b);
    *out=&opened; ++opened; return 0;
}
static int sock_connect(socket_t so,const struct sockaddr *addr,int flags) {
    const struct sockaddr_in *a=(const struct sockaddr_in *)addr;
    assert(so && flags==MSG_DONTWAIT && ntohl(a->sin_addr.s_addr)==0x7f000001 && ntohs(a->sin_port)==62078);
    return pending ? EINPROGRESS : (int)errorCode;
}
static int sock_getsockopt(socket_t so,int level,int opt,int *v,int *size) {
    assert(so && level==SOL_SOCKET && opt==SO_ERROR && *size==4); *v=(int)errorCode; return 0;
}
static bool sock_isconnected(socket_t so) { assert(so); return !pending; }
static void sock_close(socket_t so) { assert(so); ++closed; }
static int sock_receive(socket_t so,struct msghdr *msg,int flags,size_t *n) {
    assert(so && flags==MSG_DONTWAIT);
    if(!reply)return EWOULDBLOCK;
    assert(msg->msg_iov->iov_len>=reply); memset(msg->msg_iov->iov_base,0x76,reply); *n=reply; reply=0; return 0;
}
static int sock_send(socket_t so,struct msghdr *msg,int flags,size_t *n) {
    assert(so && flags==MSG_DONTWAIT); *n=msg->msg_iov->iov_len-shortSend; sent+=(uint32_t)*n; return 0;
}
'''

EXERCISE = r'''
static void ctrl(uint8_t type,uint8_t req,uint16_t value,uint16_t index,uint16_t len) {
    uint8_t data[]={type,req,value,value>>8,index,index>>8,len,len>>8};
    assert(ud.state==EP0_SETUP); memcpy(dma+UD_SETUP,data,8); ud_event(0xc040);
}
static void statusIn(void) {
    assert(ud.state==EP0_WAIT_STATUS2); ud_event(0x20c2);
    assert(lastEp==1 && lastCtl==TRBCTL_STATUS2 && !lastSize);
    ud_event(0xc042); assert(ud.state==EP0_SETUP);
}
static void dataIn(unsigned n) {
    assert(ud.state==EP0_DATA && lastEp==1 && lastCtl==TRBCTL_DATA && lastSize==n);
    ud_event(0xc042); ud_event(0x20c0);
    assert(lastEp==0 && lastCtl==TRBCTL_STATUS3); ud_event(0xc040); assert(ud.state==EP0_SETUP);
}
static void preference(void) {
    unsigned before=umx.preferences, rxArms=arms, stopped=stops;
    ctrl(0xc0,0x45,0,0,4);
    assert(umx.preferences==before && umx_config[5]==5 && dma[UD_DATA]==umx_config[5]);
    assert(!dma[UD_DATA+1] && !dma[UD_DATA+2] && !dma[UD_DATA+3]);
    dataIn(4);
    assert(umx.preferences==before+1 && ud.configured && umx.rx_busy && arms==rxArms && stops==stopped);
}
static void usbIn(const uint8_t *p,unsigned n) {
    assert(umx.rx_busy && n<=UD_FRAME_MAX); memcpy(dma+UD_RX,p,n);
    uint32_t *trb=(uint32_t *)(dma+UMX_TRB_RX); trb[2]=UD_FRAME_MAX-n; trb[3]&=~TRB_HWO;
    ud_event(0x40|(6<<1)); assert(umx.rx_busy);
}
static void txDone(void) { assert(umx.tx_busy); ud_event(0x40|(9<<1)); }
static void tcp(uint16_t dest,uint8_t flags,uint32_t seq,uint32_t ack,uint32_t n) {
    uint8_t p[5000]={}; assert(n<=sizeof(p)-36);
    umx_put32(p,6); umx_put32(p+4,36+n); umx_put32(p+8,UMX_MAGIC); umx_put16(p+12,17);
    umx_put16(p+16,330); umx_put16(p+18,dest); umx_put32(p+20,seq); umx_put32(p+24,ack);
    p[28]=0x50; p[29]=flags; umx_put16(p+30,32);
    for(unsigned off=0;off<36+n;) { unsigned l=36+n-off; if(l>2048)l=2048; usbIn(p+off,l); off+=l; }
}
int main(void) {
    uint8_t *tx=dma+UD_TX;
    ud.dma=(uintptr_t)dma; ud.mux=true; ud_start_setup();
    ud_event(0x101); ud_event(0x201); assert(setupArms==1);
    ctrl(0,5,1,0,0); statusIn(); assert(address==8);
    ctrl(0x80,6,0x100,0,18); dataIn(18); assert(dma[UD_DATA+8]==0xac);
    ctrl(0x80,6,0x200,0,9); dataIn(9); assert(dma[UD_DATA+2]==94);
    ctrl(0x80,6,0x200,0,94); dataIn(94);
    ctrl(0x80,6,0xf00,0,5); assert(stalls==1 && ud.state==EP0_SETUP);
    ctrl(0,9,1,0,0); assert(stalls==2 && !ud.configured);
    ctrl(0,9,5,0,0); assert(!ud.configured && umx.cfg_pending && umx.rx_busy);
    assert(configs==0x9a64 && mask==(configs|3) && fifo==0xb4);
    ud_event(0x20c0); assert(ud.state==EP0_WAIT_STATUS2);
    statusIn(); assert(ud.configured && arms==1);
    ctrl(0x80,8,0,0,1); dataIn(1); assert(dma[UD_DATA]==5 && strstr(logText,"get-complete"));
    ctrl(2,1,0,3,0); statusIn(); assert(clearEp==6 && arms==1);
    ctrl(2,1,0,0x84,0); statusIn(); assert(clearEp==9 && arms==1);
    puts("PASS J configuration 5, EP0 STATUS2/3, descriptor-derived bulk/FIFO IDs, no duplicate OUT");
    ctrl(0xa1,0x80,0,2,28); assert(ud.state==EP0_SETUP);
    preference(); assert(strstr(logText,"PREF1: current=5 preferred=5 device=0 default=0 mode=0 count=1"));
    ctrl(0xc0,0x45,0,1,4); ctrl(0xc0,0x45,1,0,4); ctrl(0xc0,0x45,0,0,5);
    assert(stalls==6 && umx.preferences==1 && ud.configured);
    uint8_t v[37]={0,0,0,0,0,0,0,20,0,0,0,2,0,0,0,8,0,0,0,0,
        0,0,0,2,0,0,0,17,0xfe,0xed,0xfa,0xce,0,0,0xff,0xff,7};
    usbIn(v,0); usbIn(v,20); assert(umx.negotiated && !umx.setup && txSize==20 && umx.rx==2);
    umx_poll(); assert(!online && !publishAttempts);
    txDone(); assert(!umx.tx_busy && umx.tx==1);
    preference(); assert(umx.negotiated && !umx.setup);
    tcp(62078,2,0,0,0); assert(!opened && !umx.tx_busy);
    uint8_t truncated[16]; memcpy(truncated,v+20,16); truncated[7]=16;
    usbIn(truncated,16); assert(!umx.setup);
    for(unsigned level=0;level<8;level++) {
        v[36]=level; usbIn(v+20,17); assert(umx.setup && umx_run.setups==level+1);
    }
    assert(strstr(logText,"setup rc=3") && strstr(logText,"setup rc=7"));
    assert(umx.rejected==2 && umx_run.syns==0);
    failPublish=true; umx_poll(); assert(!online && publishAttempts==1 && !edges);
    failPublish=false; for(unsigned i=0;i<1000;i++)umx_poll(); assert(publishAttempts==1);
    umx_poll(); assert(online && edges==1 && strstr(logText,"LINK1: active=1 cfg=1 setup=1 edges=1 rc=0"));
    puts("PASS K 2.8 handshake: preference stays 5 across VERSION, strict lengths, levels 0..7, TCP gated");
    usbIn(v,5); usbIn(v+5,32); assert(umx.negotiated && umx.setup && !umx.fill);
    assert(umx.tx_busy && txSize==20 && umx_get32(tx+8)==2 && !umx_get32(tx+12)); txDone();
    usbIn(v,37); assert(txSize==20 && umx.setup); txDone();
    tcp(123,2,0,0,0); assert(!opened && !umx.tx_busy);
    pending=1; tcp(62078,2,0,0,0); umx_poll(); assert(!umx.tx_busy && opened==1);
    pending=0; umx_poll(); assert(txSize==36 && tx[29]==0x12 && umx_get16(tx+14)==17); txDone();
    preference(); assert(umx.setup && umx.negotiated && !closed && umx_run.connected==1);
    tcp(62078,16,1,1,0); tcp(62078,16,1,1,4024);
    assert(sent==4024 && umx_get32(tx+24)==4025); txDone();
    for(unsigned i=0;i<1024;i++)umx_poll();
    assert(edges==1 && umx_run.forwarded==4024 && !umx_run.queued && !umx_run.completed);
    assert(strstr(logText,"FLOW1: stage=no-reply link=1 conn=1 wrote=4024 win=8192 tosvc=4024 fromsvc=0 usb_in=0"));
    reply=448; umx_poll(); assert(txSize==484 && tx[36]==0x76 && tx[483]==0x76 && umx_get32(tx+20)==1);
    assert(umx_run.queued==448 && !umx_run.completed);
    assert(strstr(logText,"service-reply")); txDone();
    assert(umx_run.completed==448 && strstr(logText,"stage=complete"));
    shortSend=1; tcp(62078,16,4025,449,20); assert(closed==1 && tx[29]==0x14); txDone(); shortSend=0;
    errorCode=ECONNREFUSED; tcp(62078,2,0,0,0); assert(closed==2 && tx[29]==0x14); txDone(); errorCode=0;
    tcp(62078,2,0,0,0); assert(opened==3 && umx.tx_busy);
    ud_event(0x101); assert(!umx.negotiated && !umx.tx_busy && !umx.rx_busy && !ud.configured && closed==3 && stops==2);
    ud_event(0x201); ctrl(0,9,5,0,0); statusIn(); usbIn(v,37); assert(txSize==20); txDone();
    umx_poll(); assert(edges==3 && online && umx_run.active && umx_run.completed==448);
    preference(); assert(umx.preferences==1 && umx_run.connected==2 && umx_run.replies==1);
    for(unsigned i=0;i<8192;i++)umx_poll();
    assert(!strstr(logText,"USB RUN1:")); position=1u<<20;
    for(unsigned i=0;i<8192;i++)umx_poll();
    char *checkpoint=strstr(logText,"USB RUN1: marbletime=1797295231 reboot=1 delay_ms=5400000 v=4 setup=11 syn=3 connected=2 replies=1 refused=2");
    assert(checkpoint && !strstr(checkpoint+1,"USB RUN1:"));
    puts("PASS cumulative USB counters survive reset; one checkpoint per MiB with no idle writes");
    puts("PASS split, combined and repeated VERSION/SETUP, real framing, port filtering, partial I/O, reconnect");
    uint8_t bad[8]={0,0,0,0,0xff,0xff,0xff,0xff}; usbIn(bad,8); assert(umx.rejected==1 && !umx.fill);
    ctrl(0,9,0,0,0); statusIn(); assert(!ud.configured && mask==3);
    umx_poll(); assert(!online && edges==4);
    failEp=9; ctrl(0,9,5,0,0); assert(!ud.configured && ud.state==EP0_SETUP && mask==3);
    failEp=99; caps=0; ctrl(0,9,5,0,0); assert(!ud.configured && mask==3);
    caps=(16u<<12)|(8u<<18); ctrl(0,9,5,0,0); ud_event(0x20c2); ud_event(0x101);
    assert(ud.state==EP0_SETUP && !ud.configured && !umx.cfg_pending);
    ud_event(0xc042); assert(ud.state==EP0_SETUP);
    ctrl(0,9,5,0,0); statusIn(); failEp=6; ctrl(0,9,5,0,0);
    assert(!ud.configured && umx.failed && umx.rx_resource==4 && mask==3);
    failEp=99; ctrl(0,9,5,0,0); statusIn(); assert(ud.configured && !umx.failed);
    umx_poll(); assert(!online && edges==4);
    usbIn(v,37); txDone(); umx_poll(); assert(online && edges==5);
    tcp(62078,2,0,0,0); txDone(); tcp(62078,16,1,1,289); txDone();
    reply=13; umx_poll(); assert(umx.tx_busy && umx_run.queued==461);
    ud_event(0x1040|(9<<1)); umx_poll(); assert(!online && edges==6 && umx.failed && umx_run.completed==448);
    puts("PASS no link before negotiation, failed publication retry, batched reconnect, no-reply and failed IN accounting");
    puts("PASS deconfiguration, invalid length, endpoint failure, insufficient pipes and reset during EP0 status");
}
'''

if __name__ == '__main__':
    main()
