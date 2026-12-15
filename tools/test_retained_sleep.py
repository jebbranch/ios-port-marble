#!/usr/bin/env python3
"""Replay the sleep files and exercise the board code with a deterministic clock and fake CPUs."""
import argparse
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FILES = ('bsd/dev/marble_keys.c', 'iokit/Kernel/IOCPU.cpp', 'iokit/Kernel/arm/MarbleCPU.cpp',
         'osfmk/arm64/cpu.c', 'osfmk/kern/clock.c', 'iokit/Kernel/arm/MarbleFramebuffer.cpp')


def replay(folder, source):
    # The local ci-src snapshot has SWEET edits already. Start at the upstream tag.
    original = subprocess.check_output(['git', '-C', source, 'archive', 'xnu-8796.141.3',
                                        FILES[1], FILES[3], FILES[4]])
    subprocess.run(['tar', '-xf', '-'], input=original, cwd=folder, check=True)
    cmd = ['git', 'apply', '-p1', *('--include=' + name for name in FILES)]
    for patch in sorted((ROOT / 'xnu/patches').glob('*.patch')):
        if patch.name > '0376-z':
            break
        data = patch.read_bytes()
        if any(('+++ b/' + name).encode() in data for name in FILES):
            subprocess.run([*cmd, '--check', patch], cwd=folder, check=True)
            subprocess.run([*cmd, patch], cwd=folder, check=True)
    for name in FILES:
        subprocess.run(['diff', '-q', source / name, folder / name], check=True)
    print('PASS replayed six files through 0376', flush=True)
    return [(folder / name).read_text() for name in FILES]


def piece(src, first, last):
    start = src.index(first)
    return src[start:src.index(last, start)]


def exercise(folder, name, program, cpp=False):
    compiler = ['clang++', '-std=c++17'] if cpp else ['clang', '-std=c11']
    compiler += ['-Wall', '-Wextra', '-Wformat=2', '-Werror', '-x', 'c++' if cpp else 'c', '-']
    subprocess.run([*compiler, '-fsyntax-only'], input=program, text=True, check=True)
    subprocess.run([*compiler, '-fsanitize=address,undefined', '-fno-sanitize-recover=all',
                    '-o', folder / name], input=program, text=True, check=True)
    subprocess.run([folder / name], check=True, timeout=10)


def test_c(folder, keys, clock, cpu):
    code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#define ARM64_BOARD_CONFIG_MARBLE 1
#define KEYS_NO_APID 0xffffu
#define KEYS_PON_RT 0x0810u
static uint32_t regs[64], keys_last_status, delays;
static uintptr_t keys_obs = (uintptr_t)regs;
static uint16_t keys_pon_apid = 1;
static bool keys_v7 = true, keys_polling, keys_wake_pressed, keys_pon_busy;
static uint8_t keys_pwr_bit = 0x80;
static void delay(unsigned n) { delays += n; }
static uint32_t keys_rd(uintptr_t base, unsigned off) { return *(uint32_t *)(base+off); }
'''
    code += piece(keys, 'static bool\nkeys_observe', 'static void\nkeys_wait_ms')
    code += piece(keys, 'int\nmarble_sleep_poll_power', 'static void\nkeys_wait(')
    code += 'static int consume(bool pok, uint8_t pon) { uint8_t gpio=1, keys_res_bit=0x40;\n'
    code += piece(keys, 'int now[3]', 'if (!pok || !gok)') + 'return now[0]; }\n'
    code = code.replace('__asm__ volatile("dmb oshst" ::: "memory");', '(void)0;')
    code = code.replace('__asm__ volatile("dsb osh" ::: "memory");', '(void)0;')
    code = code.replace('__asm__ volatile("yield" ::: "memory");', '(void)0;')
    code += r'''
static uint64_t rtclock_base_abstime, wake_abstime, hw, mach_absolutetime_asleep, mach_absolutetime_last_sleep;
static uint64_t ml_get_hwclock(void) { return hw; }
static uint64_t ml_get_abstime_offset(void) { return rtclock_base_abstime; }
static uint64_t scale_delta(uint64_t delta, int a, int b, int c) { assert(!(a|b|c)); return delta; }
static void bintime_add(uint64_t *a, uint64_t *b) { *a+=*b; }
static struct { int tick_scale_x, s_scale_ns, s_adj_nsx; uint64_t offset, bintime; } clock_calend;
static void wake(uint64_t elapsed) {
    bool has_monotonic_clock=false;
    uint64_t last_sleep_bt;
    wake_abstime=hw+rtclock_base_abstime; hw+=elapsed;
'''
    code += piece(cpu, 'rtclock_base_abstime = wake_abstime', '} else if (from_boot)')
    code += piece(clock, '/* The platform has no RTC provider.', '#endif')
    code += r'''
    assert(0);
done: assert(hw+rtclock_base_abstime==wake_abstime);
}
int main(void) {
    uint8_t val=0;
    assert(marble_sleep_poll_power()==-1); keys_polling=true; keys_pon_busy=true;
    assert(marble_sleep_poll_power()==-1 && !regs[8]); keys_pon_busy=false;
    assert(marble_sleep_poll_power()==-1 && !delays);
    assert(!keys_read(1,KEYS_PON_RT,&val) && delays==1000 && !keys_pon_busy);
    regs[10]=3; assert(marble_sleep_poll_power()==-1);
    regs[10]=1; regs[14]=0x40; assert(marble_sleep_poll_power()==0);
    regs[14]=0x80; assert(marble_sleep_poll_power()==1 && keys_wake_pressed);
    assert(regs[8]==((1u<<27)|0x100) && !consume(false,0) && keys_wake_pressed);
    regs[14]=0; assert(consume(true,0)==1 && !consume(true,0));
    assert(marble_sleep_poll_power()==0 && !keys_wake_pressed);
    puts("PASS short PON press survives release and a failed HID poll, busy/error/timeout do not inject keys");
    hw=10000; wake(380); assert(mach_absolutetime_last_sleep==380);
    hw+=123; wake(600); assert(mach_absolutetime_last_sleep==600);
    wake(0); assert(!mach_absolutetime_last_sleep && mach_absolutetime_asleep==980);
    assert(clock_calend.offset==980 && clock_calend.bintime==980);
    puts("PASS repeated sleep freezes absolute time and adds each elapsed interval exactly once");
}
'''
    exercise(folder, 'keys-clock', code)


def test_context(folder, cpu):
    code = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <setjmp.h>
#define MARBLE 1
#define SleepState 0x0800
#define ARM_CPU_ON_SLEEP_PATH 0x50535553u
#define __builtin_arm_dsb(x) ((void)0)
typedef struct { unsigned cpu_id, cpu_number, cpu_flags, cpu_sleep_token;
                 uintptr_t cpu_reset_handler, cpu_active_thread; void *cpu_user_debug; } cpu_data_t;
static cpu_data_t cpus[8];
#define BootCpuData cpus[0]
static struct { cpu_data_t *cpu_data_vaddr; } CpuDataEntries[8];
static unsigned current, bootSleeps, resumed, start_cpu_paddr=7;
static uint64_t wake_abstime;
static jmp_buf saved;
static cpu_data_t *getCpuDatap(void) { return &cpus[current]; }
static unsigned current_thread(void) { return 100+current; }
static void arm_debug_set(void *p) { assert(!p); }
static int ml_get_max_cpu_number(void) { return 7; }
static uint64_t ml_get_timebase(void) { return 4444; }
static void ml_set_reset_time(uint64_t t) { assert(t==UINT64_MAX); }
static void serial_go_to_sleep(void) { assert(!current); ++bootSleeps; }
void marble_sleep_wait(unsigned n) {
    assert(n==current && cpus[n].cpu_sleep_token==ARM_CPU_ON_SLEEP_PATH);
    assert(cpus[n].cpu_flags & SleepState);
}
static void arm_init_cpu(cpu_data_t *p) {
    assert(p==getCpuDatap() && p->cpu_active_thread==current_thread());
    resumed|=1u<<current; longjmp(saved,1);
}
static int PE_cpu_start(unsigned id,int a,int b) { assert(id && !a && !b); return 45; }
static int start(cpu_data_t *cpu_data_ptr) {
'''
    code += piece(cpu, '/* Retained CPUs are waiting', '#endif')
    code += 'return -1; }\n'
    code += piece(cpu, 'void\nml_arm_sleep(void)', '\nvoid\ncpu_machine_idle_init')
    code += 'static void PE_cpu_machine_quiesce(unsigned n) { assert(n==current); ml_arm_sleep(); }\n'
    code += piece(cpu, 'void\ncpu_sleep(void)', '/*\n *\tRoutine:\tcpu_interrupt_is_pending')
    code += r'''
int main(void) {
    for (unsigned n=0;n<8;++n) {
        CpuDataEntries[n].cpu_data_vaddr=&cpus[n]; cpus[n].cpu_number=cpus[n].cpu_id=n;
        assert(start(&cpus[n])==-1);
    }
    for (current=7;;--current) {
        if (setjmp(saved)==0) { cpu_sleep(); assert(0); }
        if (!current) break;
        assert(start(&cpus[current])==45 && cpus[current].cpu_active_thread==current_thread());
    }
    assert(resumed==255 && bootSleeps==1 && wake_abstime==4444);
    puts("PASS interrupt-stack sleep token, retained idle thread, warm cpu_start dispatch and boot timebase capture");
}
'''
    exercise(folder, 'context', code)


CPU_STUBS = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#define ARM64_BOARD_CONFIG_MARBLE 1
#define MARBLE 1
#define MARBLE_SMP_MAX_CPUS 8
#define MAX_CPUS 8
#define KERN_SUCCESS 0
#define ISB_SY 0
#define __builtin_arm_isb(x) ((void)0)
#define __builtin_arm_dsb(x) ((void)0)
#define __builtin_arm_rsr64(name) regRead(name)
#define __builtin_arm_wsr64(name,v) regWrite(name,v)
#define kprintf(...) ((void)0)
#define IOLog(...) ((void)0)
#define OSDynamicCast(t,p) static_cast<t *>(p)
using UInt32=uint32_t; using vm_offset_t=uintptr_t; using kern_return_t=int;
using integer_t=int; using thread_t=int;
enum { kIOCPUStateRunning, kIOCPUStateStopped, CPU_BOOTED, CPU_DOWN, master_cpu=0 };
static int current, refuse=-1, active, quiet, priority, polls, press, starts, finishWait;
static unsigned online=255, grp=1, hz=19200000, waits, parked;
static uint64_t now, due, timer=2;
static uint32_t pending=332, alternate=332;
static unsigned badCompare=0;
static bool early, suspended, overrideCores, quiescing, watchdog=true;
static std::string logText;
static uint64_t regRead(const char *name) {
    if (!strcmp(name,"CNTVCT_EL0")) return now;
    if (!strcmp(name,"CNTFRQ_EL0")) return hz;
    if (!strcmp(name,"ICC_HPPIR1_EL1")) { assert(!current && timer==1); return early ? (waits%2 ? pending : alternate) : 27; }
    if (!strcmp(name,"CNTV_CTL_EL0")) { assert(!current && timer==1); return now>=due ? 5 : 1; }
    if (!strcmp(name,"CNTV_CVAL_EL0")) { assert(!current && timer==1); return due+badCompare; }
    assert(!strcmp(name,"ICC_IGRPEN1_EL1")); return grp;
}
static void regWrite(const char *name, uint64_t value) {
    if (!strcmp(name,"CNTV_CVAL_EL0")) { due=value; return; }
    assert(!strcmp(name,"CNTV_CTL_EL0")); timer=value;
}
static void wfi();
static int cpu_number() { return current; }
static bool ml_get_interrupts_enabled() { return false; }
static void ml_broadcast_cpu_event(int, unsigned id) { assert(id==unsigned(current)); }
static void IOCPURunPlatformQuiesceActions() { assert(!current && parked==254); ++quiet; }
static void IOCPURunPlatformActiveActions() { assert(!current && parked==255); ++active; }
static bool marble_cpu_signal_is_enabled(unsigned i) { return online & (1u<<i); }
static void marble_log_append(const char *p,int n) { assert(n>0 && n<240 && p[n-1]=='\n'); logText.append(p,n); }
static int marble_sleep_poll_power() { ++polls; return polls==press ? 1 : press<0 ? -1 : 0; }
static void IOSleep(unsigned ms) { assert(ms==1); ++finishWait; }
struct ml_topology_cpu_t { unsigned phys_id; };
static struct Topology { unsigned num_cpus=8; ml_topology_cpu_t cpus[8]; } topology;
static Topology *ml_get_topology_info() { return &topology; }
struct Parked {};
static void ml_arm_sleep();
static int processor_exit(int);
static void panic(const char *,...) { assert(false); }
static uintptr_t ml_static_vtop(uintptr_t v) { return v; }
static void marble_secondary_entry() {}
static int marble_psci_cpu_on(unsigned,uintptr_t,unsigned) { assert(false); return -1; }
struct MarbleCPU {
    int machProcessor; unsigned state=kIOCPUStateRunning, initialized=1;
    unsigned getCPUNumber() const { return machProcessor; }
    int getMachProcessor() const { return machProcessor; }
    unsigned getCPUState() const { return state; }
    void setCPUState(unsigned s) { state=s; }
    void signalCPU(MarbleCPU *c) { assert(c==this); }
    void haltCPU(); void quiesceCPU(); void initCPU(bool); int startCPU(uintptr_t,uintptr_t);
} cpus[8];
using IOCPU=MarbleCPU;
struct CPUList { unsigned getCount(){return 8;} IOCPU *getObject(unsigned i){return &cpus[i];} } list, *gIOCPUs=&list;
enum { kIOPMTracePointSleepPlatformActions, kIOPMTracePointSleepCPUs, kIOPMTracePointSleepPlatformDriver,
       kIOPMTracePointWakeCPUs, kIOPMTracePointWakePlatformActions };
struct IOPMrootDomain {
    void tracePoint(int) {}
    void start_watchdog_timer() { assert(!watchdog); watchdog=true; }
    void stop_watchdog_timer() { assert(watchdog); watchdog=false; }
} domain;
struct IOService { static IOPMrootDomain *getPMRootDomain() { return &domain; } };
static void sched_override_available_cores_for_sleep(){ assert(!overrideCores); overrideCores=true; }
static void sched_restore_available_cores_after_sleep(){ assert(overrideCores); overrideCores=false; }
static void IOPlatformActionsPreSleep(){ assert(overrideCores); }
static void IOPlatformActionsPostResume(){ assert(!quiescing && !parked); }
static int current_thread(){ return 1; }
static int thread_kern_get_pri(int){ return priority; }
static int thread_kern_get_kernel_maxpri(){ return 99; }
static void thread_kern_set_pri(int,int p){ priority=p; }
static void ml_set_is_quiescing(bool q){ quiescing=q; }
static void console_suspend(){ assert(parked==254); suspended=true; }
static void console_resume(){ assert(suspended); suspended=false; }
'''

CPU_SWITCH = r'''
static void wfi() {
    assert(timer==1 && due>now && ++waits<2000);
    if (current) {
        assert(due-now==hz/4 && marble_sleep_state[current]==MarbleParked);
        assert(cpus[current].startCPU(0,0)==0);
    } else {
        assert(due-now<=hz/50);
        if (!early) now=due;
    }
}
static void ml_arm_sleep() {
    assert(timer==2);
    assert(marble_sleep_state[current]==MarbleParked && cpus[current].state==kIOCPUStateStopped);
    parked|=1u<<current; online&=~(1u<<current);
    if (current) throw Parked{};  // Suspend the test target until processor_start.
    assert(parked==255 && suspended && !watchdog);
    marble_sleep_wait(0); cpus[0].initCPU(false); parked&=~1u; online|=1;
}
static int processor_exit(int id) {
    assert(quiescing && current==0 && priority==99);
    if (id==refuse) return 5;
    current=id;
    try { cpus[id].quiesceCPU(); assert(id==0); }
    catch (Parked &) { assert(id!=0); }
    current=0;
    return 0;
}
static void processor_start(int id) {
    assert(id && (parked & (1u<<id)) && !quiescing && !suspended && watchdog);
    ++starts; assert(cpus[id].startCPU(0,0)==0 && marble_sleep_state[id]==MarbleReleased);
    current=id; marble_sleep_wait(id); cpus[id].initCPU(false);
    parked&=~(1u<<id); online|=1u<<id; current=0;
}
'''

CPU_TESTS = r'''
static void cycle(int key, int expected, unsigned count) {
    quiet=active=starts=polls=waits=0; logText.clear(); press=key;
    IOCPUSleepKernel();
    assert(!parked && !priority && !suspended && !overrideCores && watchdog && !quiescing);
    assert(starts==7 && active==1 && quiet==1 && timer==2 && waits==count);
    assert(marble_sleep_online()==255 && logText.find("phase=online cpu=0 current=0 status=255")!=std::string::npos);
    assert(logText.find("phase=wake cpu=0 current=0 status="+std::to_string(expected)+" ")!=std::string::npos);
    for (int i=0;i<8;++i) {
        auto n=std::to_string(i);
        auto park=logText.find("phase=park cpu="+n+" current="+n);
        auto resume=logText.find("phase=resume cpu="+n+" current="+n);
        assert(park<resume && resume!=std::string::npos && cpus[i].state==kIOCPUStateRunning);
    }
}
int main() {
    for (int i=0;i<8;++i) { cpus[i].machProcessor=i; topology.cpus[i].phys_id=i<<8; }
    assert(!marble_sleep_prepare()); marble_sleep_ready=1;
    grp=0; assert(!marble_sleep_prepare()); grp=1;
    hz=0; assert(!marble_sleep_prepare()); hz=19200000;
    online=127; assert(!marble_sleep_prepare()); online=255;
    marble_sleep_seconds=0; assert(!marble_sleep_prepare()); marble_sleep_seconds=30;
    cycle(4,1,3); assert(now==3*hz/50);
    cycle(0,0,1500); assert(now==3*hz/50+30*hz);
    assert(logText.find("waits=1500 short=0 run=0 first=0/0 last=0/0 same=0 gap=0 badcv=0 end=27/5")!=std::string::npos);
    early=true; cycle(0,-2,8);
    assert(logText.find("waits=8 short=8 run=8 first=332/1 last=332/1 same=8 gap=384000 badcv=0 end=332/1")!=std::string::npos);
    pending=1; alternate=1023; badCompare=1; cycle(0,-2,8);
    assert(logText.find("first=1/1 last=1023/1 same=4 gap=384000 badcv=8 end=1023/1")!=std::string::npos);
    early=false; badCompare=0; cycle(-1,-1,0);
    assert(logText.find("waits=0 short=0 run=0 first=0/0 last=0/0 same=0 gap=0 badcv=0 end=0/0")!=std::string::npos);
    puts("PASS GIC/timer snapshot before disable, mixed IDs, no wait, compare mismatch and 8-wake guard");
    puts("PASS 8-CPU cycles, power key, 30-second deadline, early IRQ and observer failure");
    refuse=5; quiet=active=starts=0; logText.clear(); IOCPUSleepKernel();
    assert(!quiet && !active && starts==2 && !parked && !quiescing && !overrideCores && !priority);
    assert(logText.find("phase=refused cpu=5")!=std::string::npos && marble_sleep_online()==255);
    online=127; marble_sleep_finish(); assert(finishWait==1000 && logText.find("phase=incomplete")!=std::string::npos);
    current=7; marble_sleep_state[7]=MarbleParked; waits=0; marble_sleep_wait(7);
    assert(waits==1 && marble_sleep_state[7]==MarbleReleased && timer==2);
    puts("PASS partial unwind, missing self-IPI, secondary release before and during WFI, no warm CPU_ON");
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True, help='local build checkout with xnu-8796.141.3 tag')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        keys, io, board, cpu, clock, _ = replay(folder, args.source)
        test_c(folder, keys, clock, cpu)
        test_context(folder, cpu)
        code = CPU_STUBS + piece(board, 'enum { MarbleRunning', '/* SMCCC')
        code = code.replace(r'__asm__ volatile("dsb sy\n\tisb\n\twfi\n\tisb" ::: "memory");', 'wfi();')
        code += piece(board, 'void\nMarbleCPU::initCPU', 'void\nMarbleCPU::signalCPU')
        code += piece(board, 'kern_return_t\nMarbleCPU::startCPU', 'const OSSymbol *\nMarbleCPU::getCPUName')
        code += CPU_SWITCH + piece(io, 'void\nIOCPUSleepKernel(void)', 'static bool\nis_IOCPU_disabled')
        exercise(folder, 'sleep', code + CPU_TESTS, cpp=True)


if __name__ == '__main__':
    main()
