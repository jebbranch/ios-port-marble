#!/usr/bin/env python3
"""Exercise the actual LD1 witness and Mach IPC hooks without a phone."""
import argparse
from pathlib import Path
import subprocess
import struct
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from read_lockdown_diag import decode

ROOT = Path(__file__).resolve().parents[1]
FILES = ('bsd/conf/files', 'bsd/dev/marble_lddiag.c', 'bsd/dev/marble_sample.c',
         'bsd/kern/kern_exit.c', 'osfmk/ipc/Makefile', 'osfmk/ipc/mach_msg.c',
         'osfmk/ipc/marble_lddiag.h', 'osfmk/kern/exception.c')


STUB = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <pthread.h>
#define ARM64_BOARD_CONFIG_MARBLE 1
#ifndef __printflike
#define __printflike(a,b) __attribute__((format(printf,a,b)))
#endif
#define relaxed memory_order_relaxed
#define os_atomic_load(p,m) atomic_load_explicit(p,m)
#define os_atomic_inc_orig(p,m) atomic_fetch_add_explicit(p,1,m)
#define os_atomic_inc(p,m) ((void)atomic_fetch_add_explicit(p,1,m))
#define os_atomic_cmpxchg(p,o,n,m) ({ __typeof__(atomic_load(p)) old=(o); atomic_compare_exchange_strong_explicit(p,&old,n,m,m); })
typedef struct { int pid; uint64_t uid; const char *p_comm; } *proc_t;
typedef struct { uint64_t pc,lr; bool valid; } arm_saved_state_t;
static struct { uint64_t mach_header_vm_address; } task = {0x100000000ULL};
static __typeof__(*((proc_t)0)) client = {75,101,"lockdownd"}, server = {89,102,"fairplayd.H2"};
static proc_t process = &client;
#define PROC_NULL NULL
static uint64_t now;
static int boot_enabled;
static arm_saved_state_t regs = {0x181234567ULL,0x1009779b8ULL,true};
static proc_t current_proc(void) { return process; }
static int proc_pid(proc_t p) { return p->pid; }
static uint64_t proc_uniqueid(proc_t p) { return p->uid; }
#define current_task() (&task)
static uint64_t mach_absolute_time(void) { return now; }
static void absolutetime_to_nanoseconds(uint64_t ticks,uint64_t *out) { *out=ticks; }
static int PE_parse_boot_argn(const char *key,void *out,int n) {
    assert(n==4); *(uint32_t *)out=!strcmp(key,"marbletime")?1797318352:boot_enabled; return 1;
}
static char ring[1024*1024];
static size_t used, longest;
static pthread_mutex_t log_lock = PTHREAD_MUTEX_INITIALIZER;
void marble_log_append(const char *s,int n) {
    assert(n>1 && n<240 && s[0]=='\n' && s[n-1]=='\n' && !memchr(s,0,n));
    pthread_mutex_lock(&log_lock);
    assert(used+n<sizeof(ring)); memcpy(ring+used,s,n); used+=n; ring[used]=0;
    if ((size_t)n>longest) longest=n;
    pthread_mutex_unlock(&log_lock);
}
static void clear(void) { used=0; ring[0]=0; }
static void expect(const char *s) { if(!strstr(ring,s)) {fprintf(stderr,"missing %s\n%s",s,ring); abort();} }
static unsigned occurrences(const char *s) {
    unsigned n=0; for (const char *p=ring;(p=strstr(p,s));p+=strlen(s)) ++n; return n;
}
typedef uint64_t mach_vm_address_t, mach_msg_option64_t;
typedef unsigned mach_msg_size_t,mach_msg_trailer_size_t,mach_port_name_t,mach_port_seqno_t;
typedef unsigned mach_msg_option_t,mach_msg_qos_t,mach_msg_timeout_t,mach_msg_priority_t;
typedef unsigned mach_msg_return_t;
typedef int *ipc_object_t,*ipc_space_t,*vm_map_t;
struct port { uint64_t ip_context; };
typedef struct { unsigned msgh_bits,msgh_size; mach_port_name_t msgh_remote_port,msgh_local_port,msgh_reserved; int msgh_id; } mach_msg_user_header_t;
typedef struct { mach_msg_user_header_t header; unsigned count; } mach_msg_user_base_t;
typedef struct { unsigned msgdh_size; } mach_msg_aux_header_t;
typedef struct { struct port *msgh_remote_port,*msgh_local_port; int msgh_id; unsigned msgh_size; } khdr;
typedef struct { khdr header; unsigned ikm_ppriority,ikm_qos_override; } *ipc_kmsg_t;
#define ikm_header(k) (&(k)->header)
typedef struct {
    ipc_object_t ith_object; unsigned ith_state;
    uint64_t ith_msg_addr,ith_aux_addr; unsigned ith_max_msize,ith_max_asize,ith_msize,ith_asize;
    mach_port_name_t ith_receiver_name; mach_msg_option64_t ith_option;
    ipc_kmsg_t ith_kmsg; mach_port_seqno_t ith_seqno; void *ith_knote;
} *thread_t;
static __typeof__(*((thread_t)0)) thread;
static thread_t current_thread(void) { return &thread; }
static uint64_t thread_tid(thread_t t) { assert(t==&thread); return 1234; }
static arm_saved_state_t *find_user_regs(thread_t t) { assert(t==&thread); return &regs; }
#define is_saved_state64(s) ((s)->valid)
#define get_saved_state_pc(s) ((s)->pc)
#define get_saved_state_lr(s) ((s)->lr)
#define MACH_MSG_SUCCESS 0
#define MACH_SEND_MSG_TOO_SMALL 0x10000001u
#define MACH_SEND_TOO_LARGE 0x10000002u
#define MACH_RCV_TOO_LARGE 0x10004004u
#define MACH_RCV_INVALID_DATA 0x10004008u
#define MACH_RCV_BODY_ERROR 0x10004010u
#define MACH_MSG_MASK 0
#define MACH64_RCV_LINEAR_VECTOR (1ULL<<32)
#define MACH64_RCV_LARGE (1ULL<<33)
#define MACH64_RCV_STACK (1ULL<<34)
#define MACH64_RCV_LARGE_IDENTITY (1ULL<<35)
#define MACH64_SEND_MSG 1
#define MACH64_MACH_MSG2 2
#define MACH64_RCV_MSG 4
#define MACH_RCV_TIMEOUT 8
#define MACH_MSGH_BITS_COMPLEX 0x80000000u
#define MACH_MSG_DESC_MIN_SIZE 8
#define MACH_PORT_NULL 0
#define ITH_KNOTE_NULL NULL
#define THREAD_ABORTSAFE 0
#define FALSE 0
#define KERNEL_DEBUG_CONSTANT(...) ((void)0)
#define VM_KERNEL_ADDRPERM(p) ((uint64_t)(p)^0x7257475000000000ULL)
static const unsigned ipc_kmsg_max_body_space=65536;
static int backing;
static ipc_space_t current_space(void) { return &backing; }
static vm_map_t current_map(void) { return &backing; }
static unsigned get_error,copyin_error,send_error,copyout_error,put_error,receive_error;
static unsigned releases,continuations;
static struct port dst={42},rp={43};
static ipc_kmsg_t message(int id) {
    ipc_kmsg_t k=calloc(1,sizeof(*k)); assert(k); k->header=(khdr){&dst,&rp,id,96}; return k;
}
static unsigned ipc_kmsg_get_from_user(uint64_t a,unsigned s,uint64_t x,unsigned z,mach_msg_user_header_t h,unsigned d,uint64_t o,ipc_kmsg_t *k) {
    (void)a;(void)s;(void)x;(void)z;(void)d;(void)o;
    if(!get_error) *k=message(h.msgh_id); return get_error;
}
static unsigned ipc_kmsg_copyin_from_user(ipc_kmsg_t k,ipc_space_t s,vm_map_t m,unsigned p,uint64_t *o,bool f) {
    (void)k;(void)s;(void)m;(void)p;(void)o;(void)f; return copyin_error;
}
static void ipc_kmsg_free(ipc_kmsg_t k) { free(k); }
static unsigned ipc_kmsg_send(ipc_kmsg_t k,uint64_t o,unsigned t) { (void)o;(void)t; if(!send_error) free(k); return send_error; }
static unsigned ipc_kmsg_copyout_pseudo(ipc_kmsg_t k,ipc_space_t s,vm_map_t m) { (void)k;(void)s;(void)m; return 0; }
static unsigned ipc_kmsg_put_to_user(ipc_kmsg_t k,uint64_t o,uint64_t a,unsigned s,uint64_t x,unsigned z,unsigned t,unsigned *ms,unsigned *as) {
    (void)o;(void)a;(void)s;(void)x;(void)z;(void)t; if(ms)*ms=96; if(as)*as=0; free(k); return put_error;
}
static void mach_msg_receive_results_complete(ipc_object_t o) { assert(o==&backing); }
static void io_release(ipc_object_t o) { assert(o==&backing); ++releases; }
static int copyout(const void *s,uint64_t d,size_t n) { (void)s;(void)d;(void)n; return 0; }
static void ipc_importance_clean(ipc_kmsg_t k) { (void)k; }
static void ipc_importance_unreceive(ipc_kmsg_t k,unsigned o) { (void)k;(void)o; }
static void ipc_voucher_receive_postprocessing(ipc_kmsg_t k,unsigned o) { (void)k;(void)o; }
static unsigned ipc_kmsg_copyout(ipc_kmsg_t k,ipc_space_t s,vm_map_t m,unsigned o) {
    (void)s;(void)m;(void)o; k->header.msgh_remote_port=NULL; k->header.msgh_local_port=NULL; return copyout_error;
}
static unsigned ipc_kmsg_trailer_size(unsigned o,thread_t t) { (void)o;(void)t; return 0; }
static void ipc_kmsg_add_trailer(ipc_kmsg_t k,ipc_space_t s,uint64_t o,thread_t t,unsigned q,int b,uint64_t c) {
    (void)k;(void)s;(void)o;(void)t;(void)q;(void)b;(void)c;
}
static unsigned msg_receive_error(ipc_kmsg_t k,uint64_t o,uint64_t a,unsigned s,uint64_t x,unsigned z,unsigned q,ipc_space_t p,unsigned *ms,unsigned *as) {
    (void)q;(void)p; return ipc_kmsg_put_to_user(k,o,a,s,x,z,0,ms,as);
}
static unsigned ipc_mqueue_copyin(ipc_space_t s,unsigned n,ipc_object_t *o) { (void)s;(void)n; *o=&backing; return receive_error; }
typedef ipc_object_t ipc_port_t;
#define ip_object_to_port(o) (o)
static unsigned mach_msg_rcv_link_special_reply_port(ipc_port_t p,unsigned n) { (void)p;(void)n; return 0; }
static void ipc_mqueue_receive(ipc_object_t o,uint64_t f,unsigned s,unsigned a,unsigned t,int b,bool c) {
    (void)o;(void)f;(void)s;(void)a;(void)t;(void)b; assert(c); ++continuations;
    thread.ith_state=0;thread.ith_kmsg=message(process==&client?1303:1203);
}
#define io_waitq(o) (o)
static void thread_poll_yield(thread_t t) { (void)t; }
'''

CHECKS = r'''
static unsigned send_msg(int id) {
    mach_msg_user_header_t h={.msgh_id=id};
    return mach_msg_trap_send(1,0,MACH64_SEND_MSG|MACH64_MACH_MSG2,0,0,false,h,96,0,0);
}
static unsigned send_shape(unsigned size,unsigned bits,unsigned count) {
    mach_msg_user_header_t h={.msgh_id=1203,.msgh_bits=bits};
    return mach_msg_trap_send(1,0,MACH64_SEND_MSG|MACH64_MACH_MSG2,0,0,false,h,size,0,count);
}
static void receive_msg(int id,unsigned state) {
    thread.ith_object=&backing;thread.ith_state=state;thread.ith_kmsg=state?NULL:message(id);
    thread.ith_msg_addr=1;thread.ith_max_msize=128;thread.ith_option=0;
    assert(mach_msg_receive_results()==(state?state:(copyout_error?copyout_error:put_error)));
}
static void *claim(void *arg) { (void)arg; marble_lddiag_msg(MARBLE_LD_WAIT,0,0,0,0,0); return NULL; }
int main(void) {
    marble_lddiag_start(); assert(!used && !marble_lddiag_enabled);
    boot_enabled=2;marble_lddiag_start(); assert(!used && !marble_lddiag_enabled);
    boot_enabled=1;marble_lddiag_start();expect("arm marbletime=1797318352 actors=64 records=2048 misc=32\n");
    assert(send_msg(1203)==0); expect("ph=3 id=1203 sz=96 rc=0");
    assert(mach_msg_trap_receive(1,0,MACH64_RCV_MSG,0,0,128,0,77)==0);
    expect("ph=5 id=1303");expect("ph=6 id=1303");assert(continuations==1 && releases==1);
    process=&server;assert(send_msg(1303)==0);receive_msg(1203,0);
    marble_lddiag_exit(process,0);expect("req=0/1 rep=1/0 err=0 events=5\n");
    fwrite(ring,1,used,stdout);
    process=&client;clear();
    assert(send_shape(1,0,0)==MACH_SEND_MSG_TOO_SMALL);
    assert(send_shape(65540,0,0)==MACH_SEND_TOO_LARGE);
    assert(send_shape(sizeof(mach_msg_user_header_t),MACH_MSGH_BITS_COMPLEX,0)==MACH_SEND_MSG_TOO_SMALL);
    assert(send_shape(32,MACH_MSGH_BITS_COMPLEX,99)==MACH_SEND_MSG_TOO_SMALL);
    assert(send_shape(32,0,1)==MACH_SEND_TOO_LARGE);
    get_error=17;assert(send_msg(1203)==17);get_error=0;
    copyin_error=18;assert(send_msg(1203)==18);copyin_error=0;
    send_error=19;assert(send_msg(1203)==19);send_error=0;
    for(unsigned i=0;i<2;i++) { copyout_error=i?MACH_RCV_BODY_ERROR:20;receive_msg(1303,0); }
    copyout_error=0;put_error=MACH_RCV_INVALID_DATA;receive_msg(1303,0);put_error=0;
    receive_msg(0,21);receive_error=22;assert(mach_msg_trap_receive(1,0,MACH64_RCV_MSG,0,0,128,0,77)==22);receive_error=0;
    marble_lddiag_exit(process,0);expect("req=1/0 rep=0/1 err=13");
    clear();process=&server;server.p_comm="fairplayd.H2x";assert(send_msg(1303)==0);assert(!used);
    server.p_comm="fairplayd.H2";server.uid=103;pthread_t workers[16];
    for(unsigned i=0;i<16;i++) assert(!pthread_create(&workers[i],NULL,claim,NULL));
    for(unsigned i=0;i<16;i++) assert(!pthread_join(workers[i],NULL));
    assert(occurrences("pid=89 uid=103 who=2\n")==1);
    clear();server.uid=104;server.pid=INT32_MAX;now=UINT64_MAX;
    task.mach_header_vm_address=regs.pc=regs.lr=UINT64_MAX;
    marble_lddiag_msg(MARBLE_LD_SEND,1203,UINT32_MAX,UINT32_MAX,UINT64_MAX,UINT64_MAX);
    marble_lddiag_exit(process,-1);assert(!strstr(ring,"drop format"));
    clear();uint64_t maximum=UINT64_MAX;
    marble_ld_emit("MARBLE LD1 counts pid=%d uid=%llu send=%u/%u/%u wait=%u recv=%u/%u req=%u/%u rep=%u/%u err=%u events=%u\n",
        INT32_MAX,maximum,UINT32_MAX,UINT32_MAX,UINT32_MAX,UINT32_MAX,UINT32_MAX,UINT32_MAX,
        UINT32_MAX,UINT32_MAX,UINT32_MAX,UINT32_MAX,UINT32_MAX,UINT32_MAX);
    assert(!strstr(ring,"drop format"));
    regs.valid=false;clear();marble_lddiag_exit(process,0);expect("mh=0 pc=0 lr=0\n");regs.valid=true;
    marble_ld_emit("%0240u\n",0u);expect("MARBLE LD1 drop format\n");
    clear();for(unsigned i=0;i<80;i++) {server.uid=200+i;marble_lddiag_msg(MARBLE_LD_WAIT,0,0,0,0,0);}
    assert(occurrences("MARBLE LD1 limit actors\n")==1);
    process=&client;clear();atomic_store(&marble_ld_records,2047);
    marble_lddiag_msg(MARBLE_LD_SEND,1203,96,0,0,0);
    marble_lddiag_msg(MARBLE_LD_SEND,1203,96,0,0,0);
    marble_lddiag_msg(MARBLE_LD_SEND,1203,96,0,0,0);
    assert(occurrences("MARBLE LD1 limit records\n")==1);
    marble_lddiag_enabled=0;clear();assert(send_msg(1203)==0);receive_msg(1303,0);assert(!used);
    fprintf(stderr,"PASS: actual LD1 and IPC send/receive code, success/errors, freed messages, actor races, PID reuse and limits; max write %zu B\n",longest);
}
'''


def piece(text, start, end):
    first = text.index(start)
    return text[first:text.index(end, first)]


def simulate(source):
    header = (source / 'osfmk/ipc/marble_lddiag.h').read_text()
    diag = (source / 'bsd/dev/marble_lddiag.c').read_text()
    exception = (source / 'osfmk/kern/exception.c').read_text()
    ipc = (source / 'osfmk/ipc/mach_msg.c').read_text()
    code = (STUB + header + piece(exception, 'uint64_t\nmarble_lddiag_mh(void)', '\n/*')
            + diag[diag.index('extern void marble_log_append('):diag.rindex('#endif')]
            + piece(ipc, 'mach_msg_return_t\nmach_msg_receive_results_kevent(', '\nvoid\nmach_msg_receive_continue(')
            + piece(ipc, 'static mach_msg_return_t\nmach_msg_trap_send(', '\n/*\n *  Routine:    mach_msg_overwrite_trap')
            + CHECKS)
    with tempfile.TemporaryDirectory(prefix='marble-lddiag-') as tmp:
        exe = Path(tmp) / 'test'
        cmd = ['clang', '-std=gnu11', '-Wall', '-Wextra', '-Wformat=2', '-Werror', '-x', 'c', '-']
        subprocess.run([*cmd, '-fsyntax-only'], input=code, text=True, check=True)
        subprocess.run([*cmd, '-fsanitize=address,undefined', '-fno-sanitize-recover=all', '-o', exe],
                       input=code, text=True, check=True)
        sample = subprocess.check_output([exe], timeout=20)
        raw = struct.pack('<8sIIQQ', b'SWEETLOG', 1, 4 << 20, len(sample), 1).ljust(4096, b'\0')
        report = decode(raw + sample.ljust(4 << 20, b'\0'), '1797318352')
        assert report['observed'] == dict(client_1203_sent=1, server_1203_dequeued=1,
                                          server_1203_copied=1, server_1303_sent=1, client_1303_copied=1)
        # On every other board, even undefined hook arguments must disappear.
        disabled = '#include <stdint.h>\n' + header + '\nvoid probe(void){ MARBLE_LD_MSG(undefined_arguments); }\n'
        subprocess.run([*cmd, '-fsyntax-only'], input=disabled, text=True, check=True)


def replay(source):
    patch = ROOT / 'xnu/patches/0382-marble-lockdown-ipc-diag.patch'
    original = subprocess.check_output(['git', '-C', str(source), 'diff', '45a4752', '5c5f303', '--', *FILES])
    assert original == patch.read_bytes(), '0382 differs from the committed source diff'
    for standard in (False, True):
        with tempfile.TemporaryDirectory(prefix='marble-ld-replay-') as tmp:
            folder = Path(tmp)
            # First prove exact replay on the clean, committed build baseline.
            base = '1b191cb' if standard else '45a4752'
            for name in FILES:
                if name in ('bsd/dev/marble_lddiag.c', 'osfmk/ipc/marble_lddiag.h'):
                    continue
                data = subprocess.run(['git', '-C', str(source), 'show', base + ':' + name],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if data.returncode:
                    assert standard and name == 'bsd/dev/marble_sample.c'
                    continue
                path = folder / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data.stdout)
            patches = sorted((ROOT / 'xnu/patches').glob('*.patch')) if standard else [patch]
            for p in patches:
                if p.name > patch.name or not any(('+++ b/' + n).encode() in p.read_bytes() for n in FILES):
                    continue
                cmd = ['git', 'apply', '-p1', *('--include=' + n for n in FILES)]
                subprocess.run([*cmd, '--check', p], cwd=folder, check=True, capture_output=True)
                subprocess.run([*cmd, p], cwd=folder, check=True, capture_output=True)
            for name in FILES:
                if standard and name == 'bsd/conf/files':
                    assert (folder / name).read_text().count('bsd/dev/marble_lddiag.c') == 1
                else:
                    assert (folder / name).read_bytes() == (source / name).read_bytes(), name
            simulate(folder)
            print('PASS:', 'standard series' if standard else 'clean 0381 baseline', '0382 replay matches build sources')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--source', required=True, type=Path)
    ap.add_argument('--replay', action='store_true')
    args = ap.parse_args()
    simulate(args.source)
    if args.replay:
        replay(args.source)


if __name__ == '__main__':
    main()
