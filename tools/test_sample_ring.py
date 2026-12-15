#!/usr/bin/env python3
"""Exercise the actual 0381 sampler, with synthetic tasks and a memory-backed log."""
import argparse
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read_sample_ring import decode


STUB = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef __unused
#define __unused __attribute__((unused))
#endif
#ifndef __printflike
#define __printflike(a,b) __attribute__((format(printf,a,b)))
#endif
#define KERN_SUCCESS 0
#define VM_MAP_NULL NULL
#define TASK_NULL NULL
#define Z_WAITOK 1
#define PROC_RETURNED 1
#define PROC_ALLPROCLIST 1
#define PZERO 0
typedef int kern_return_t, wait_result_t, *vm_map_t;
typedef struct { uint64_t pc, lr, sp, fp; bool valid; } arm_saved_state_t;
typedef struct thread { uint64_t id; arm_saved_state_t *ss; struct thread *next; } *thread_t;
typedef struct { bool active; vm_map_t map; uint64_t mach_header_vm_address; thread_t threads; } *task_t;
typedef struct { uint64_t sr_slide; } *vm_shared_region_t;
typedef struct { int pid; const char *name; task_t task; } *proc_t;
static int backing, locked, maps, regions, allocs, reads, started, sleeps, max_record;
static int start_rc, no_memory, no_map, no_region, read_error, call_count, frame_count = 16;
static bool backwards;
static char ring[1024 * 1024];
static size_t used;
static const char *target = "lockdownd";
static arm_saved_state_t state = {0x180001234ULL,0x100022094ULL,0x16a000000ULL,0x16a000100ULL,true};
static struct thread threads[65];
static struct { uint64_t sr_slide; } region = {0x31000};
static __typeof__(*((task_t)0)) task = {true, &backing, 0x100000000ULL, threads};
static __typeof__(*((proc_t)0)) procs[] = {{11,"notlockdownd",&task},{75,"lockdownd",&task}};
int hz = 100;
#define queue_iterate(head,it,type,entry) for ((it)=*(head); (it); (it)=(it)->next)
static void task_lock(task_t t) { assert(t == &task && !locked); locked = 1; }
static void task_unlock(task_t t) { assert(t == &task && locked); locked = 0; }
static arm_saved_state_t *find_user_regs(thread_t t) { assert(locked); return t->ss; }
static uint64_t thread_tid(thread_t t) { assert(locked); return t->id; }
#define is_saved_state64(ss) ((ss)->valid)
#define get_saved_state_pc(ss) ((ss)->pc)
#define get_saved_state_lr(ss) ((ss)->lr)
#define get_saved_state_sp(ss) ((ss)->sp)
#define get_saved_state_fp(ss) ((ss)->fp)
static vm_map_t get_task_map_reference(task_t t) {
    assert(!locked && t == &task); if (no_map) return NULL; ++maps; return &backing;
}
static void vm_map_deallocate(vm_map_t m) { assert(!locked && m == &backing && maps == 1); --maps; }
static vm_shared_region_t vm_shared_region_get(task_t t) {
    assert(!locked && t == &task); if (no_region) return NULL; ++regions; return (vm_shared_region_t)&region;
}
static void vm_shared_region_deallocate(vm_shared_region_t r) { assert(r && regions == 1); --regions; }
static void *kalloc_data(size_t bytes, int flag) {
    assert(!locked && flag == Z_WAITOK); if (no_memory) return NULL; ++allocs; return malloc(bytes);
}
static void kfree_data(void *p, size_t bytes) { assert(!locked && bytes && p && allocs == 1); free(p); --allocs; }
static int vm_map_read_user(vm_map_t m, uint64_t fp, uint64_t *frame, size_t bytes) {
    assert(!locked && maps == 1 && m == &backing && bytes == 16);
    unsigned index = (unsigned)((fp-state.fp)/16);
    ++reads;
    if (read_error && index == 2) return 1;
    frame[0] = backwards ? fp : ((int)index+1 == frame_count ? 0 : fp+16);
    frame[1] = 0x10000ddf4ULL + 4*index;
    return 0;
}
static int proc_pid(proc_t p) { return p->pid; }
static void proc_name(int pid, char *name, int len) { strlcpy(name, procs[pid == 75].name, len); }
task_t proc_task(proc_t p) { return p->task; }
static void proc_iterate(int flags, int (*cb)(proc_t,void*), void *arg, void *filter, void *ctx) {
    assert(flags == PROC_ALLPROCLIST && !filter && !ctx);
    ++call_count;
    for (unsigned i=0; i<2; ++i) assert(cb(&procs[i], arg) == PROC_RETURNED);
}
static int PE_parse_boot_arg_str(const char *key, char *out, int n) {
    assert(!strcmp(key,"marblesample")); if (!target) return 0; strlcpy(out,target,n); return 1;
}
static int PE_parse_boot_argn(const char *key, uint32_t *out, int n) {
    assert(!strcmp(key,"marbletime") && n==4); *out=1797311828; return 1;
}
static void (*worker)(void *, wait_result_t);
static int kernel_thread_start(void (*fn)(void*,wait_result_t), void *arg, thread_t *out) {
    assert(!arg); ++started; *out = threads; worker=fn; return start_rc;
}
static void thread_deallocate(thread_t t) { assert(t == threads && !start_rc); }
static void tsleep(int *chan, int pri, const char *name, int ticks) {
    assert(chan && !pri && !strcmp(name,"marblesmp") && ticks == (sleeps ? 120 : 90)*hz); ++sleeps;
}
void marble_log_append(const char *s, int n) {
    assert(!locked && n > 2 && n < 192 && s[0]=='\n' && s[n-1]=='\n');
    assert(used+n < sizeof(ring) && !memchr(s,0,n));
    if (n>max_record) max_record=n;
    memcpy(ring+used,s,n); used+=n; ring[used]=0;
}
'''

CHECKS = r'''
static void clear_log(void) {
    assert(!locked && !maps && !regions && !allocs);
    used=0; ring[0]=0; reads=0;
}
static void expect(const char *text) {
    if (!strstr(ring,text)) { fprintf(stderr,"missing %s\n%.500s\n",text,ring); abort(); }
}
static void one_round(void) {
    clear_log();
    struct marble_sample_round round = {.index=1};
    assert(marble_sample_proc(&procs[1], &round)==PROC_RETURNED);
    assert(!locked && !maps && !regions && !allocs);
}
int main(void) {
    for (unsigned i=0; i<65; ++i) threads[i]=(struct thread){1000+i,&state,NULL};
    target="-"; marble_sample_start(); assert(!started && !used);
    target="lockdownd"; start_rc=5; marble_sample_start(); expect("names=lockdownd rc=5\n");
    clear_log(); start_rc=0; marble_sample_start(); worker(NULL,0);
    assert(call_count==40 && sleeps==41 && reads==640);
    assert(!strstr(ring,"drop") && !strstr(ring,"notlockdownd"));
    expect("arm marbletime=1797311828 names=lockdownd rc=0\n");
    expect("done s=39 scanned=2 matched=1 sampled=1\n");
    expect("regs s=0 pid=75 tid=1000 pc=180001234 lr=100022094 sp=16a000000 n=16 stop=end\n");
    expect("bt s=0 pid=75 tid=1000 at=12 10000de24 10000de28 10000de2c 10000de30\n");
    fwrite(ring,1,used,stdout);
    clear_log(); target="configd"; sleeps=0; marble_sample_start(); worker(NULL,0);
    expect("done s=0 scanned=2 matched=0 sampled=0\n"); assert(!reads);
    target="configd,lockdownd"; marble_sample_start();
    procs[1].task=NULL; one_round(); expect("missing s=1 pid=75 name=lockdownd\n"); procs[1].task=&task;
    no_map=1; one_round(); expect("why=map\n"); no_map=0;
    no_memory=1; one_round(); expect("why=alloc\n"); no_memory=0;
    task.active=false; one_round(); expect("why=changed\n"); task.active=true;
    task.map=NULL; one_round(); expect("why=changed\n"); task.map=&backing;
    no_region=1; one_round(); expect("region=0 slide=0"); no_region=0;
    threads[0].ss=NULL; one_round(); expect("saved=0 skip=1 excess=0"); threads[0].ss=&state;
    state.valid=false; one_round(); expect("saved=0 skip=1 excess=0"); state.valid=true;
    uint64_t fp=state.fp;
    state.fp=0; one_round(); expect("n=0 stop=nofp"); assert(!reads);
    state.fp=7; one_round(); expect("n=0 stop=align"); assert(!reads); state.fp=fp;
    read_error=1; one_round(); expect("n=2 stop=read"); expect("at=0 10000ddf4 10000ddf8 0 0\n"); read_error=0;
    backwards=true; one_round(); expect("n=1 stop=order"); backwards=false;
    frame_count=17; one_round(); expect("n=16 stop=limit"); assert(reads==16);
    frame_count=5; one_round(); expect("n=5 stop=end"); expect("at=4 10000de04 0 0 0\n");
    for (unsigned i=0; i<64; ++i) threads[i].next=&threads[i+1];
    state.pc=state.lr=state.sp=threads[0].id=UINT64_MAX;
    one_round(); expect("saved=64 skip=0 excess=1"); assert(reads==320 && !strstr(ring,"drop"));
    marble_sample_emit("%0200u\n",0u); expect("MARBLE SMP2 drop format\n");
    clear_log();
    fprintf(stderr,"PASS: 40 rounds, 16 frames, longest write %d B, failure paths and lock/ref balance\n",max_record);
}
'''


def simulate(source):
    bsd = (source / 'bsd/dev/marble_sample.c').read_text()
    osf = (source / 'osfmk/kern/exception.c').read_text()
    first = osf.index('extern void marble_sample_emit(')
    code = (STUB + bsd[bsd.index('extern task_t proc_task('):] + '\n'
            + osf[first:osf.index('#endif /* ARM64_BOARD_CONFIG_MARBLE */', first)] + CHECKS)
    cmd = ['clang', '-Wall', '-Wextra', '-Wformat=2', '-Werror', '-std=c11', '-x', 'c', '-']
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / 'test'
        subprocess.run([*cmd, '-fsyntax-only'], input=code, text=True, check=True)
        subprocess.run([*cmd, '-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-o', exe],
                       input=code, text=True, check=True)
        return subprocess.check_output([exe])


def check_decode(sample):
    stamp = '1797311828'
    size = 4 << 20
    cfg = b'MARBLE CFG1: marbletime=1797311828 cfg=m1 touch=0/1 noconsole=1 batt=0 glink=0 i2c=0 logsecs=1 wpa=0\n'

    def ring(data, stale=b''):
        header = struct.pack('<8sIIQQ', b'SWEETLOG', 1, size, len(data), 42)
        window = data[-size:]
        if len(data) > size:
            cut = len(data) % size
            window = window[-cut:] + window[:-cut]
        return header.ljust(4096, b'\0') + (window + stale).ljust(size, b'\0')

    def reject(raw, match, text=None):
        try:
            decode(raw, stamp, text)
        except ValueError as exc:
            assert match in str(exc), exc
        else:
            raise AssertionError('accepted ' + match)

    data = cfg + b'unterminated console output' + sample
    raw = ring(data, b'marbletime=1797304270\n' + sample)
    report = decode(raw, stamp, data)
    assert report['armed'] and report['cfg1'] and len(report['rounds']) == 40
    for i, record in enumerate(report['rounds']):
        thread = record['tasks']['75']['threads']['1000']
        assert record['s'] == i and thread['bt'] == [f'{0x10000ddf4 + j*4:x}' for j in range(16)]
    wrapped = decode(ring(b'\n' * size + data), stamp)
    assert wrapped['wrapped'] and wrapped['rounds'] == report['rounds']
    reject(raw[:-1], 'incomplete ring')
    reject(raw, 'differs', data[:-1])
    reject(ring(data.replace(stamp.encode(), b'1797304270', 1)), 'mixed boot')
    group = next(line for line in sample.splitlines(True) if b' at=8 ' in line)
    reject(ring(data.replace(group, b'', 1)), 'frame group')
    reject(ring(data.replace(group, group * 2, 1)), 'frame group')
    reject(ring(data.replace(group, group.replace(b'1000 ', b'1001 '), 1)), 'missing thread')
    reject(ring(data.replace(b'saved=1', b'saved=2', 1)), 'missing thread')
    reject(ring(data.replace(b'n=16 ', b'n=15 ', 1)), 'nonzero padding')
    reject(ring(data.replace(group, b'MARBLE SMP2 drop format\n', 1)), 'format drop')
    reject(ring(data[:-1]), 'torn final')
    reject(ring(data[:data.rindex(b'MARBLE SMP2 done')]), 'unfinished last round')
    print('PASS: 640 frames reassembled, stale tail ignored, wrap and 11 negative cases checked')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', type=Path, required=True)
    sample = simulate(ap.parse_args().source)
    assert sample.count(b'MARBLE SMP2 done ') == 40 and sample.count(b'MARBLE SMP2 bt ') == 160
    check_decode(sample)
