#!/usr/bin/env python3
"""Replay both GPU baselines, then exercise the actual guarded reads and lock samples."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
GPU = Path('iokit/Kernel/arm/MarbleGpu/Adreno740')
FILES = (GPU / 'NativeAdrenoSubmit.cpp', GPU / 'NativeAdrenoPublish.cpp')
DIAG = ROOT / 'xnu/marble-diag-2026-12-10'


def apply(folder, patch):
    cmd = ['git', 'apply', '-p1', *['--include=' + str(p) for p in FILES]]
    subprocess.run([*cmd, '--check', patch], cwd=folder, check=True)
    subprocess.run([*cmd, patch], cwd=folder, check=True)


def replay(folder, overlay, source):
    if overlay:
        (folder / GPU).mkdir(parents=True)
        for path in FILES:
            shutil.copyfile(DIAG / path.name, folder / path)
    else:
        apply(folder, ROOT / 'xnu/patches/0312-marble-gpu-gmu-start.patch')
    apply(folder, ROOT / 'xnu/patches/0372-marble-gpu-ib-diagnostics.patch')
    if overlay:
        apply(folder, DIAG / '0372-overlay-ib-diagnostics.patch')
    apply(folder, ROOT / 'xnu/patches/0375-marble-ui-heartbeat.patch')
    if overlay:
        if source:
            for path in FILES:
                subprocess.run(['diff', '-q', source / path, folder / path], check=True)
    return [(folder / path).read_text() for path in FILES]


def piece(text, begin, end):
    at = text.index(begin)
    return text[at:text.index(end, at)]


def harness(submit, publish, overlay):
    code = STUBS + piece(publish, 'static uint32_t microseconds(', '/* Whether the CP')
    code += piece(publish, 'static void marbleLockSample(', 'IOReturn AGXDeviceUserClient::run(')
    code += 'static void configure() {\n' + piece(publish, '    unsigned inspect=0;', '    gpuTraceInit();') + '}\n'
    assert publish.index('marble_inspect_ib=PE_parse_boot_argn') < publish.index('g.service=service;g.published=true;')
    assert publish.index('const IOReturn status=runTimed(') < publish.index('marbleLockSample(method,')
    if overlay:
        code += piece(submit, 'struct IbSnapshot {', '/* The value the SMMU faulted at')
    code += '''
static void capture(NativeAdrenoVm *vm,const Buffer *buffers,size_t count) {
    NativeAdrenoVm *const vm_=vm;
    assert(vm && buffers && count==1);
'''
    if overlay:
        code += '    uint64_t queue=1;\n'
        code += piece(submit, '    const bool inspect=marble_inspect_ib;', '    if(!vm)vm=vm_;')
    code += piece(submit, '    if(marble_inspect_ib) {', '    target->useContext(')
    code += '}\n'
    # A normal submission must still reach the real validation and publication paths.
    chain = piece(submit, 'IOReturn NativeAdrenoSubmit::submit(NativeAdrenoVm *',
                  'IOReturn NativeAdrenoSubmit::observeFence(')
    assert chain.index('vm_->describe(') < chain.index('vm_->holdJob(') < chain.index('vm_->publishMapped(')
    assert chain.index('target->submitFramed(') > chain.index('vm_->publishMapped(')
    run = piece(publish, 'IOReturn AGXDeviceUserClient::run(', '/* The processes')
    assert run.index('marbleCallBegin(') < run.index('runTimed(') < run.index('marbleCallEnd(')
    code += piece(publish, 'enum { WatchCalls=', 'static uint32_t microseconds(')
    return code + f'constexpr bool overlay={str(overlay).lower()};\n' + TESTS


STUBS = r'''
#include <cassert>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <string>
enum {LockWaited,LockHeld,LockSince,LockProbe,LockClockWords,NativeAdrenoMethodSubmit=5};
struct Device { int lock; } g;
static bool IOLockTryLock(int) { return false; }
static void IOLockLock(int) {}
static void IOLockUnlock(int) {}
static bool marble_inspect_ib;
static int setting=-1;
static bool PE_parse_boot_argn(const char *name, unsigned *out, size_t size) {
    assert(!strcmp(name,"marbleibdiag") && size==sizeof(*out));
    if (setting<0) return false;
    *out=unsigned(setting); return true;
}
static std::string logText;
static void marble_log_append(const char *line,int n) {
    assert(n>0 && n<240 && line[n-1]=='\n'); logText.append(line,n);
}
static void absolutetime_to_nanoseconds(uint64_t ticks,uint64_t *out) { *out=ticks*1000; }
static uint64_t mach_absolute_time() {return 45000;}
static int proc_selfpid() {return 59;}
constexpr int kIOReturnSuccess=0;
enum {SubmitMaxBuffers=128};
struct Buffer {uint64_t iova,bytes;};
struct NativeAdrenoVm {
    uint64_t words=0;
    int peekWords(uint64_t,uint32_t *out,size_t n) {
        words+=n; memset(out,0,n*sizeof(*out)); return kIOReturnSuccess;
    }
};
struct Ring { unsigned lastSubmitted() { return 1; } } ringMock, *target=&ringMock;
static uint32_t native_adreno_ib_log[4][32],native_adreno_ib_log_count;
[[maybe_unused]] static void IOLog(const char *,...) __attribute__((format(printf,1,2)));
static void IOLog(const char *,...) {}
'''

TESTS = r'''
int main() {
    NativeAdrenoVm vm{};
    Buffer b{0x100000000ULL,90112};
    for (int choice : {-1,0,2}) {
        setting=choice; configure(); assert(!marble_inspect_ib);
        capture(&vm,&b,1); assert(vm.words==0 && native_adreno_ib_log_count==0);
    }
    if (overlay) assert(logText.find("IB1: n=1 scan=0 buffers=1 first=90112")!=std::string::npos);
    uint64_t clock[LockClockWords]={50,200,0};
    marbleLockSample(5,0,44500,clock);
    assert(logText.find("pid=59 m=5 n=1 scan=0 total_us=500 wait_us=50 held_us=200 slow=0 rc=0")!=std::string::npos);
    logText.clear(); marbleLockSample(6,0,44500,clock); assert(logText.empty());
    clock[LockHeld]=8000; marbleLockSample(4,1,33000,clock);
    assert(logText.find("m=4 n=1 scan=0 total_us=12000 wait_us=50 held_us=8000 slow=1 rc=0x1")!=std::string::npos);
    logText.clear(); clock[LockHeld]=0; clock[LockWaited]=9000;
    marbleLockSample(6,0,33000,clock); assert(logText.find("m=6 n=1")!=std::string::npos);
    logText.clear(); marbleLockSample(0,0,0,clock); marbleLockSample(UINT32_MAX,0,0,clock); assert(logText.empty());
    setting=1; configure(); assert(marble_inspect_ib); capture(&vm,&b,1);
    assert(native_adreno_ib_log_count==1 && vm.words==(overlay ? 128+b.bytes/4+28 : 28));
    if (overlay) assert(logText.find("IB1: n=4 scan=1")!=std::string::npos);
    uint64_t slots[33][LockClockWords]={};
    marbleCallBegin(slots[0],1000,5);
    marbleCallPhase(slots[0],WatchWait);
    for(unsigned i=1;i<33;i++) marbleCallBegin(slots[i],5000,6);
    assert(!slots[32][LockProbe]);
    for(unsigned i=1;i<33;i++) marbleCallEnd(slots[i],6);
    logText.clear(); marble_gpu_heartbeat(1,2001000);
    assert(logText.find("calls=33/32 sub=1/0 live=1 wait=1 held=0 lost=1 id=2 pid=59 m=5 phase=2 ms=2000")!=std::string::npos);
    lockTimed(slots[0]); marble_gpu_heartbeat(2,3001000);
    assert(logText.find("wait=0 held=1 lost=1 id=2 pid=59 m=5 phase=3 ms=3000")!=std::string::npos);
    unlockTimed(slots[0]); marbleCallEnd(slots[0],5);
    marble_gpu_heartbeat(3,4001000);
    assert(logText.find("calls=33/33 sub=1/1 live=0")!=std::string::npos);
    puts("PASS oldest call survives 32 concurrent exits, slot exhaustion, waiting, held and returned");
    printf("PASS %s: normal diagnostic reads=0, opt-in reads=%llu words, lock timing and threshold OK\n",
           overlay ? "dxb overlay" : "standard",(unsigned long long)vm.words);
}
'''


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', type=Path, help='compare the overlaid files to the dxb build')
    args = ap.parse_args()
    if not __debug__:
        ap.error('requires assertions')
    for overlay in (False, True):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            program = harness(*replay(folder, overlay, args.source), overlay)
            cc = ['clang++', '-std=c++17', '-Wall', '-Wextra', '-Wformat=2', '-Werror', '-x', 'c++', '-']
            subprocess.run([*cc, '-fsyntax-only'], input=program, text=True, check=True)
            subprocess.run([*cc, '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                            '-o', folder / 'test'], input=program, text=True, check=True)
            subprocess.run([folder / 'test'], check=True)


if __name__ == '__main__':
    main()
