#!/usr/bin/env python3
"""Replay the framebuffer patches and exercise their methods with fake IOKit timers."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FILE = Path('iokit/Kernel/arm/MarbleFramebuffer.cpp')


def replay(temp, source):
    for patch in sorted((ROOT / 'xnu/patches').glob('*.patch')):
        if patch.name > '0375-z' or ('+++ b/' + str(FILE)).encode() not in patch.read_bytes():
            continue
        apply = ['git', 'apply', '-p1', '--include=' + str(FILE)]
        subprocess.run([*apply, '--check', patch], cwd=temp, check=True)
        subprocess.run([*apply, patch], cwd=temp, check=True)
        print('replay', patch.name, flush=True)
    if source:
        subprocess.run(['diff', '-q', source / FILE, temp / FILE], check=True)
    return (temp / FILE).read_text()


def methods(src):
    def between(first, last):
        start = src.index(first)
        return src[start:src.index(last, start)]

    # Copy the declarations only; the DPU MMIO helpers are exercised by their
    # separate register-model test and should not be inertly compiled here.
    if 'namespace {\n\nstatic uint32_t\nmarble_dpu_read32' in src:
        class_end = src.index('namespace {\n\nstatic uint32_t\nmarble_dpu_read32')
    else:
        class_end = src.index('class IOMobileFramebufferUserClient :')
    decl = src[src.index('enum {'):class_end]
    decl = decl.replace('OSDeclareDefaultStructors(AppleCLCD);', 'public:')
    dpu_stubs = ''
    if 'bool\nAppleCLCD::setDpuContext(' in src:
        dpu_stubs = r'''
bool AppleCLCD::setupDpuScanout() { return false; }
bool AppleCLCD::setupDpuSmmu() { return false; }
bool AppleCLCD::setDpuContext(MarbleDpuContext *, uintptr_t) { return false; }
bool AppleCLCD::restoreDpuContexts() { return true; }
bool AppleCLCD::dpuFlip(uint32_t) { return false; }
uint32_t AppleCLCD::dpuPresent() { return 0; }
'''
    start_end = ('bool\nAppleCLCD::setDpuContext('
                 if 'bool\nAppleCLCD::setDpuContext(' in src
                 else 'void\nAppleCLCD::rearm(')
    return (decl + '\n' + CLIENT
            + between('bool\nAppleCLCD::start(', start_end)
            + between('void\nAppleCLCD::rearm(', 'void\nAppleCLCD::addClient(')
            + between('static uint32_t\nget32(', 'bool\nIOMobileFramebufferUserClient::initWithTask(')
            + dpu_stubs)


STUBS = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>
#include <vector>
namespace marble_dpu_scanout {
[[maybe_unused]] static constexpr unsigned kPipeCount = 8;
}
#define OSDeclareDefaultStructors(name)
#define OSDefineMetaClassAndStructors(name,base)
#define APPLE_KEXT_OVERRIDE override
#define OSSafeReleaseNULL(p) do { if (p) (p)->release(); (p) = nullptr; } while (0)
using SInt64 = int64_t;
static int marble_console_muted;
static bool locked, metal = true, known = true, retryAvailable = true;
static uint32_t requestedHz = 30;
static uint32_t submitted, retired, queries;
static uint64_t nowUS = 100;
static std::string logText;
struct OSObject {};
struct IOService : OSObject {
    virtual bool start(IOService *) { return true; }
    void registerService() {}
    template<class... T> void setProperty(T...) {}
};
static const char *kIOUserClientClassKey = "client";
static constexpr int kIOReturnSuccess = 0;
struct IOMemoryMap {};
struct IOBufferMemoryDescriptor {};
struct IOLock {} lock;
static IOLock *IOLockAlloc() { return &lock; }
static void IOLockLock(IOLock *) { assert(!locked); locked=true; }
static void IOLockUnlock(IOLock *) { assert(locked); locked=false; }
static void *IOMalloc(size_t size) __attribute__((unused));
static void *IOMalloc(size_t size) { return std::malloc(size); }
struct OSArray {
    static OSArray *withCapacity(int) { static OSArray clients; return &clients; }
    unsigned getCount() { return 0; }
    OSObject *getObject(unsigned) { return nullptr; }
};
struct IOTimerEventSource {
    uint64_t deadline = 0;
    static IOTimerEventSource *timerEventSource(OSObject *, void (*)(OSObject *,IOTimerEventSource *)) {
        static IOTimerEventSource timers[16];
        static unsigned n;
        assert(n<16);
        return &timers[n++];
    }
    int setTimeoutUS(uint32_t us) { deadline=nowUS+us; return 0; }
    int wakeAtTime(uint64_t when) { deadline=when; return 0; }
    void release() {}
};
struct IOWorkLoop {
    unsigned count;
    static IOWorkLoop *workLoop() { static IOWorkLoop loop; loop.count=0; return &loop; }
    int addEventSource(IOTimerEventSource *) { return ++count==2 && !retryAvailable ? 1 : 0; }
    void release() {}
};
struct PE_Video { uint64_t v_baseAddr, v_width, v_height, v_rowBytes; };
static void PE_current_console(PE_Video *v) { *v={1,1080,2400,4320}; }
static bool PE_parse_boot_argn(const char *key, void *out, int len) {
    assert(len==4);
    uint32_t value = !strcmp(key,"marblefb_hz") ? requestedHz : !strcmp(key,"marblegpu") ? 2 :
                     !strcmp(key,"marblemetal") ? metal : 0;
    memcpy(out,&value,4);
    return true;
}
static uint64_t mach_absolute_time() { return nowUS; }
static void marble_gpu_heartbeat(uint32_t, uint64_t) {}
static void absolutetime_to_nanoseconds(uint64_t t,uint64_t *ns) { *ns=t*1000; }
static void nanoseconds_to_absolutetime(uint64_t ns,uint64_t *t) { *t=ns/1000; }
static void IOLog(const char *,...) __attribute__((format(printf,1,2)));
static void IOLog(const char *,...) {}
static void marble_log_append(const char *line,int n) {
    assert(!locked && n>0 && n<240 && line[n-1]=='\n'); logText.append(line,n);
}
static int proc_selfpid() { return 59; }
static bool native_adreno_owner_fences(int owner,uint32_t *out,uint32_t *done,uint32_t *detail) {
    assert(!locked && owner==59); ++queries;
    if (detail) detail[2]=known ? 2 : 1;
    if (known) { *out=submitted; *done=retired; }
    return known;
}
static void OSAddAtomic64(int d,volatile SInt64 *p) {
    assert(!locked && *p+d>=0); *p+=d;
}
struct Page { SInt64 words[8]{}; void *getBytesNoCopy() {return words;} };
struct Memory { size_t size; size_t getLength() {return size;} };
struct MarbleSurface {
    uint32_t id, width=1125, height=2436, bytesPerRow=4608, offset=0, pixelFormat=0x42475241;
    uint16_t bytesPerElement=4;
    uint8_t elementWidth=1, elementHeight=1;
    Page page, *state=&page;
    Memory backing{}, *memory=&backing;
    std::vector<uint32_t> pixels;
    int refs=0;
    uint32_t reads=0;
    void release() { assert(!locked && refs>0); --refs; }
    SInt64 held() { return page.words[3]; }
    uintptr_t kernelAddress() {
        assert(!locked);
        if (id!=1) { assert(refs>0 && (!metal || held()>0)); ++reads; nowUS+=5000; }
        return reinterpret_cast<uintptr_t>(pixels.data());
    }
} surfaces[4];
static MarbleSurface *marble_surface_create_physical(uint64_t,uint32_t,uint32_t,uint32_t,uint32_t) {
    return &surfaces[1];
}
static MarbleSurface *marble_surface_copy(uint32_t id) {
    assert(!locked);
    if (!id || id>=4) return nullptr;
    ++surfaces[id].refs;
    return &surfaces[id];
}
'''

CLIENT = r'''
class IOMobileFramebufferUserClient : public OSObject {
public:
    void notify(uint32_t,const uint64_t *,uint32_t) {}
};
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', type=Path, help='also compare to the XNU build tree')
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        program = STUBS + methods(replay(temp, args.source)) + TESTS
        compiler = ['clang++', '-std=c++17', '-Wall', '-Wextra', '-Wformat=2', '-Werror', '-x', 'c++', '-']
        subprocess.run([*compiler, '-fsyntax-only'], input=program, text=True, check=True)
        subprocess.run([*compiler, '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                        '-o', temp / 'test'], input=program, text=True, check=True)
        subprocess.run([temp / 'test'], check=True)


TESTS = r'''
static void queue(AppleCLCD &fb,uint32_t id) {
    uint8_t rec[MARBLE_FB_SWAP_REC_SIZE]={};
    auto put=[&](int off,uint32_t v) { memcpy(rec+off,&v,4); };
    put(0x50,7); put(0x54,id); put(0x104,1); put(0xcc,1125); put(0xd0,2436);
    fb.swap(rec);
}
static void tick(AppleCLCD &fb) {
    nowUS=fb.fVsync->deadline; AppleCLCD::vsyncFired(&fb,fb.fVsync);
}
static void retry(AppleCLCD &fb) {
    nowUS+=1000; AppleCLCD::retryFired(&fb,fb.fRetry);
}
static void balanced() {
    for (auto &s : surfaces) assert(s.refs==0 && s.held()==0);
    assert(!locked);
}
int main() {
    for (unsigned i=1;i<4;i++) {
        auto &s=surfaces[i]; s.id=i;
        s.pixels.resize(i==1 ? 1080*2400 : 1152*2436,i);
        s.backing.size=s.pixels.size()*4;
    }
    auto &panel=surfaces[1].pixels;
    auto &a=surfaces[2], &b=surfaces[3];
    requestedHz=30; AppleCLCD fb{}; assert(fb.start(nullptr) && fb.fMetal && fb.fFlushTicks==2 && fb.fVsyncUS==16667);
    submitted=5; retired=4; queue(fb,2); queue(fb,3);
    assert(!a.held() && b.held()==1 && fb.fReplaced==1);
    tick(fb); assert(!fb.fCopying && b.reads==0);
    tick(fb); assert(fb.fCopying && !fb.fDirty && fb.fDeferred==1 && b.reads==0);
    submitted=9; queue(fb,2); assert(a.held()==1 && b.held()==1);
    known=false; retry(fb); assert(b.reads==0 && fb.fCopying);
    known=true; retired=5; retry(fb);
    assert(b.reads==1 && !b.held() && a.held()==1 && panel.back()==3 && fb.fFrames==1);
    assert(logText.find("held=1 f=5/5 k=2 p=2")!=std::string::npos);
    assert(logText.find("B=10368000 ok=1 defer=1 drop=1 bad=0")!=std::string::npos);
    assert(logText.find("COST1: ok=1 avg_us=5000")!=std::string::npos);
    auto prior=queries; marble_ui_heartbeat(0);
    assert(logText.find("UI LIVE1: b=1 off=0 vs=2")!=std::string::npos);
    assert(logText.find("copies=1 f=5/5 q=2 age_ms=5")!=std::string::npos);
    marble_ui_heartbeat(1); assert(logText.find("b=2 ")==std::string::npos && queries==prior);
    retired=9; a.pixels[18*1152+22]=42; a.pixels[(18+2399)*1152+22+1079]=43;
    tick(fb); auto due=fb.fVsync->deadline; tick(fb);
    assert(panel.front()==42 && panel.back()==43 && fb.fVsync->deadline==due+16667);
    balanced(); puts("PASS latest pending, active hold, fixed target, busy retry, crop, byte count and cadence");

    known=false; queue(fb,3); tick(fb); tick(fb);
    assert(!fb.fActive.captured && fb.fCopying && b.held()==1);
    known=true; submitted=12; retired=11; retry(fb); assert(fb.fActive.target==12 && b.reads==1);
    submitted=13; retired=12; retry(fb); assert(b.reads==2); balanced();
    known=false; queue(fb,3); tick(fb); tick(fb);
    for (int n=0;n<32;n++) retry(fb);
    assert(!fb.fCopying && fb.fExpired==1 && b.reads==2); balanced();
    assert(logText.find("WAKE1:")==std::string::npos);
    queue(fb,3); tick(fb); tick(fb); queue(fb,2); fb.power(true); fb.power(true);
    nowUS+=1100000; marble_ui_heartbeat(0); assert(logText.find("LIVE1: b=2")==std::string::npos);
    nowUS-=1100000;
    assert(!a.held() && b.held()==1); queue(fb,2); assert(!a.held());
    fb.power(false); retry(fb); assert(!fb.fDirty && !fb.fCopying && b.reads==2); balanced();
    assert(logText.find("POWER1: gen=1 off=1 metal=1\nMARBLE FB POWER1: gen=2 off=0 metal=1\n")!=std::string::npos);
    assert(logText.find("WAKE1:")==std::string::npos);
    known=true; submitted=0; queue(fb,2); tick(fb); tick(fb); assert(a.reads==2); balanced();
    assert(logText.find("WAKE1: gen=2 pid=59 id=7 held=1 f=0/12 B=10368000 ok=4\n")!=std::string::npos);
    queue(fb,2); tick(fb); tick(fb); balanced();
    assert(logText.find("WAKE1:")==logText.rfind("WAKE1:"));
    fb.power(true); fb.power(false); submitted=14; queue(fb,2); tick(fb); tick(fb);
    assert(logText.find("WAKE1: gen=4")==std::string::npos);
    retired=14; retry(fb); balanced();
    assert(logText.find("WAKE1: gen=4 pid=59 id=7 held=1 f=14/14 B=10368000 ok=6\n")!=std::string::npos);
    puts("PASS deferred capture, bounded retries, power generation, off-state discard and fresh wake");

    retryAvailable=false; AppleCLCD slow{}; assert(slow.start(nullptr) && !slow.fRetry);
    known=false; queue(slow,3); for (int i=0;i<7;i++) tick(slow);
    assert(slow.fExpired==1 && b.reads==2); balanced();
    known=true; submitted=UINT32_MAX; retired=1; queue(slow,3); tick(slow);
    assert(b.reads==3 && slow.fFrames==1); balanced();
    a.backing.size=16; queue(slow,2); tick(slow); tick(slow);
    assert(slow.fExpired==2 && slow.fFrames==1 && panel.front()==3); balanced();
    queue(slow,99); tick(slow); tick(slow); assert(slow.fExpired==3); balanced();
    nowUS+=100000; slow.rearm(slow.fVsync);
    assert(slow.fMissed==1 && slow.fVsync->deadline==nowUS+16667);
    puts("PASS vsync fallback, age limit, wrap, invalid source, missing ID and missed tick");

    AppleCLCD rate{}; assert(rate.start(nullptr)); logText.clear();
    queue(rate,3); tick(rate); tick(rate);
    for (int i=0;i<30;i++) { queue(rate,3); tick(rate); tick(rate); }
    assert(logText.find("RATE1: us=1000020 copies=30 bad=0 busy=0 drop=0 gap50=0 maxgap_us=33334 total=31")!=std::string::npos);
    known=false; queue(rate,3); for (int i=0;i<60;i++) tick(rate);
    queue(rate,3); for (int i=0;i<7;i++) tick(rate);
    assert(logText.find("copies=0 bad=2 busy=2 drop=0 gap50=0 maxgap_us=0 total=31")!=std::string::npos);
    balanced(); puts("PASS elapsed 30-copy window and reset to zero copies under persistent contention");
    auto before=queries; auto reads=b.reads; known=true; metal=false; AppleCLCD cpu{}; assert(cpu.start(nullptr) && !cpu.fMetal);
    queue(cpu,3); balanced(); tick(cpu); tick(cpu); assert(b.reads==reads+1 && queries==before); balanced();
    puts("PASS CPU renderer still presents without GPU access");

    metal=true; retryAvailable=true; submitted=retired=19;
    for (unsigned hz : {60u, 120u}) {
        requestedHz=hz; logText.clear(); AppleCLCD full{};
        unsigned period=hz==120 ? 8333 : 16667;
        assert(full.start(nullptr) && full.fFlushTicks==1 && full.fVsyncUS==period);
        assert(logText=="MARBLE FB RATECFG: hz="+std::to_string(hz)+" tick_us="+std::to_string(period)+" flush_ticks=1\n");
        uint64_t due=nowUS+period;
        reads=b.reads;
        for (unsigned n=1;n<=3;n++) {
            assert(full.fVsync->deadline==due);
            queue(full,3); tick(full); due+=period;
            assert(full.fVsync->deadline==due && full.fFrames==n && b.reads==reads+n && !full.fMissed);
            balanced();
        }
        assert(logText.find("div=1 held=1 f=19/19 k=2")!=std::string::npos);
    }
    puts("PASS 60/120 Hz RATECFG and three consecutive copies at 16667/8333 us deadlines");
}
'''

if __name__ == '__main__':
    main()
