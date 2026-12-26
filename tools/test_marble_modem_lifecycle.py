#!/usr/bin/env python3
"""Host-test the extracted 0405 PAS lifecycle block with mocked SCM/PA access."""

import argparse
from pathlib import Path
import subprocess
import tempfile


HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "marble_modem_mp_assign.h"

typedef void *DTEntry;
#define kSuccess 1
#define EIO 5
#define PT_LOAD 1u
#define MDT_TYPE_MASK 0x07000000u
#define MDT_TYPE_HASH 0x02000000u
#ifdef TEST_LOW
#define MODEM_META_PA 0xa9000000ull
static uint32_t low_arg = MODEM_META_PA;
static uint64_t handoff[8] = {
  0x31444e4843504d53ull, MODEM_META_PA, MODEM_META_PA + 0x290000,
  0xa8000000, 0xb1100000, 0xa8fff000, 0xa9600000, 0x840400000ull
};
#else
#define MODEM_META_PA 0xf5000000ull
#endif
#define MODEM_META_MAX 0x2000u
#define MODEM_LOAD_PA 0x8bc00000ull
#define MODEM_LOAD_SIZE 0x13200000ull

struct fw_hdr { char magic[8]; uint32_t version, count, entries_off, reserved; };
struct fw_entry { char name[32]; uint32_t off, size; };
struct elf32_ehdr {
  uint8_t ident[16]; uint16_t type, machine; uint32_t version, entry, phoff;
  uint32_t shoff, flags; uint16_t ehsize, phentsize, phnum, shentsize, shnum, shstrndx;
} __attribute__((packed));
struct elf32_phdr {
  uint32_t type, offset, vaddr, paddr, filesz, memsz, flags, align;
} __attribute__((packed));

static uint8_t fw[1024];
static const uint64_t blob_pair[2] = {0x10000000ull, sizeof(fw)};
static int selected_pas = 4;
static int fail_memsetup;
static int fail_init;
static int fail_auth;
static int fail_load_copy;
static unsigned copy_calls;
static uint64_t copy_dst[8];
static uint32_t copy_len[8];
static unsigned zero_calls;
static uint64_t zero_dst[8];
static uint32_t zero_len[8];
static uint32_t scm_cmd[8];
static uint32_t scm_arginfo[8];
static uint64_t scm_arg0[8], scm_arg1[8], scm_arg2[8];
static unsigned scm_calls;
static int assign_selected, assign_result;
static unsigned assign_calls;
static uint32_t assign_low;
READY_HOOK_DECLARATIONS

static void test_dsb(void) {}
static int PE_parse_boot_argn(const char *name, void *out, unsigned size) {
#ifdef TEST_LOW
  if (!strcmp(name, "marblemodemlow") && size == 4) {
    memcpy(out, &low_arg, 4);
    return 1;
  }
#endif
  if (!strcmp(name, "marblemodemassign") && size == sizeof(int)) {
    memcpy(out, &assign_selected, size);
    return 1;
  }
  if (strcmp(name, "marblemodempas") || size != sizeof(int)) return 0;
  *(int *)out = selected_pas;
  return 1;
}
static int SecureDTLookupEntry(DTEntry a, const char *path, DTEntry *out) {
  (void)a; if (strcmp(path, "/chosen/memory-map")) return -1; *out = (DTEntry)1; return kSuccess;
}
static int SecureDTGetProperty(DTEntry e, const char *name, const void **data, unsigned *len) {
  (void)e; if (strcmp(name, "RAMDisk")) return -1; *data = blob_pair; *len = sizeof(blob_pair); return kSuccess;
}
static int sa_read_phys(void *out, uint64_t pa, uint32_t n) {
#ifdef TEST_LOW
  if (pa == MODEM_META_PA + MODEM_META_MAX && n == sizeof(handoff)) {
    memcpy(out, handoff, n);
    return 0;
  }
#endif
  if (pa < blob_pair[0] || pa - blob_pair[0] > sizeof(fw) || n > sizeof(fw) - (pa - blob_pair[0])) return -1;
  memcpy(out, fw + (size_t)(pa - blob_pair[0]), n); return 0;
}
static int sa_copy_phys(uint64_t dst, uint64_t src, uint32_t n) {
  (void)src;
  unsigned ix = copy_calls++;
  if (ix < 8) { copy_dst[ix] = dst; copy_len[ix] = n; }
  return fail_load_copy && ix == 2 ? -1 : 0;
}
static int sa_zero_phys(uint64_t dst, uint32_t n) {
  unsigned ix = zero_calls++;
  if (ix < 8) { zero_dst[ix] = dst; zero_len[ix] = n; }
  return 0;
}
static int sa_modem_assign_shared(uint32_t low) {
  assert(stage == 2);
  assign_calls++;
  assign_low = low;
  stage = 3;
  return assign_result;
}
static uint64_t sa_scm_retry64(uint32_t svc, uint32_t cmd, uint32_t arginfo,
    uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3,
    uint64_t *r1, uint64_t *r2) {
  assert(svc == 2); (void)a3;
  unsigned ix = scm_calls++;
  assert(ix < 8);
  scm_cmd[ix] = cmd; scm_arginfo[ix] = arginfo;
  scm_arg0[ix] = a0; scm_arg1[ix] = a1; scm_arg2[ix] = a2;
  *r1 = 0; *r2 = 0;
  if (cmd == 1 && fail_init) return (uint64_t)-27;
  if (cmd == 1 && a0 == 99) return (uint64_t)-27;
  if (cmd == 2 && fail_memsetup) return (uint64_t)-12;
  if (cmd == 5 && fail_auth) return (uint64_t)-13;
  return 0;
}

/* Extracted production function follows. */
0405_FUNCTION

static void build_fw(void) {
  struct fw_hdr h = {{'M','A','R','B','L','E','F','W'}, 1, 4, sizeof(struct fw_hdr), 0};
  struct fw_entry e[4] = {0};
  strcpy(e[0].name,"modem.mdt"); e[0].off=184; e[0].size=180;
  strcpy(e[1].name,"modem.b01"); e[1].off=400; e[1].size=4;
  strcpy(e[2].name,"modem.b02"); e[2].off=404; e[2].size=0;
  strcpy(e[3].name,"modem.b03"); e[3].off=408; e[3].size=16;
  memcpy(fw,&h,sizeof(h)); memcpy(fw+sizeof(h),e,sizeof(e));
  struct elf32_ehdr eh = {0};
  eh.ident[0]=0x7f; eh.ident[1]='E'; eh.ident[2]='L'; eh.ident[3]='F'; eh.ident[4]=1; eh.ident[5]=1; eh.ident[6]=1;
  eh.version=1; eh.ehsize=sizeof(eh); eh.phoff=sizeof(eh); eh.phentsize=sizeof(struct elf32_phdr); eh.phnum=4;
  memcpy(fw+e[0].off,&eh,sizeof(eh));
  struct elf32_phdr p[4] = {0};
  p[0].type=0; p[0].filesz=180;
  p[1].type=PT_LOAD; p[1].paddr=0x8bc00000u; p[1].filesz=4; p[1].memsz=0x1000; p[1].flags=0x08000000u;
  p[2].type=PT_LOAD; p[2].paddr=0x9edff000u; p[2].filesz=0; p[2].memsz=0x1000; p[2].flags=0x08000000u;
  p[3].type=0; p[3].filesz=16; p[3].flags=MDT_TYPE_HASH;
  memcpy(fw+e[0].off+sizeof(eh),p,sizeof(p));
  memcpy(fw+e[1].off,"DATA",4); memset(fw+e[3].off,0xa5,16);
}

static void reset(void) {
  fail_init=fail_memsetup=fail_auth=fail_load_copy=0; copy_calls=zero_calls=scm_calls=0;
  assign_selected=assign_result=0; assign_calls=0; assign_low=0;
  memset(copy_dst,0,sizeof(copy_dst)); memset(zero_dst,0,sizeof(zero_dst)); memset(scm_cmd,0,sizeof(scm_cmd));
  READY_HOOK_RESET
}
int main(void) {
  build_fw();
#ifdef TEST_LOW
  for (unsigned i = 0; i < 8; ++i) {
    uint64_t saved = handoff[i];
    handoff[i] = 0;
    reset(); marble_modem_pas_probe();
    assert(!scm_calls && !copy_calls && !zero_calls);
    handoff[i] = saved;
  }
  low_arg = 0xf5000000u;
  reset(); marble_modem_pas_probe();
  assert(!scm_calls && !copy_calls && !zero_calls);
  low_arg = MODEM_META_PA;
#endif
  selected_pas=4; reset(); marble_modem_pas_probe();
  assert(scm_calls==3 && scm_cmd[0]==1 && scm_cmd[1]==2 && scm_cmd[2]==5);
  assert(scm_arginfo[0]==0x82 && scm_arg0[0]==4 && scm_arg1[0]==MODEM_META_PA);
  assert(scm_arginfo[1]==0x03 && scm_arg0[1]==4 && scm_arg1[1]==MODEM_LOAD_PA && scm_arg2[1]==MODEM_LOAD_SIZE);
  assert(scm_arginfo[2]==0x01 && scm_arg0[2]==4);
  assert(copy_calls==3 && copy_dst[2]==MODEM_LOAD_PA && copy_len[2]==4);
  assert(zero_calls==2 && zero_dst[0]==MODEM_LOAD_PA+4 && zero_len[0]==0xffc);
  assert(zero_dst[1]==0x9edff000ull && zero_len[1]==0x1000);
  READY_SUCCESS_ASSERT

#ifdef TEST_LOW
  reset(); assign_selected=1; marble_modem_pas_probe();
  assert(assign_calls==1 && assign_low==MODEM_META_PA && stage==3);
  assert(scm_calls==3 && scm_cmd[0]==1 && scm_cmd[1]==2 && scm_cmd[2]==5);
  READY_ASSIGN_SUCCESS_ASSERT

  reset(); assign_selected=1; assign_result=EIO; marble_modem_pas_probe();
  assert(assign_calls==1 && assign_low==MODEM_META_PA && stage==3);
  assert(scm_calls==0 && copy_calls==2 && zero_calls==0);
  READY_EARLY_ASSERT

  reset(); assign_selected=2; marble_modem_pas_probe();
  assert(!assign_calls && !scm_calls && !copy_calls && !zero_calls);
  reset(); assign_selected=1; selected_pas=99; marble_modem_pas_probe();
  assert(!assign_calls && !scm_calls && !copy_calls && !zero_calls);
  selected_pas=4; assign_selected=0;
  reset(); assign_selected=1; sa_modem_active_requested=0; sa_modem_glink_requested=0;
  marble_modem_pas_probe();
  assert(!assign_calls && !scm_calls && stage==0);
  sa_modem_active_requested=sa_modem_glink_requested=1;
#endif

  reset(); selected_pas=99; marble_modem_pas_probe();
  assert(scm_calls==1 && scm_cmd[0]==1 && scm_arg0[0]==99);
  assert(copy_calls==2 && zero_calls==0);
  READY_PAS99_ASSERT

  reset(); selected_pas=4; fail_init=1; marble_modem_pas_probe();
  assert(scm_calls==1 && scm_cmd[0]==1 && copy_calls==2 && zero_calls==0);
  READY_EARLY_ASSERT

  reset(); fail_memsetup=1; marble_modem_pas_probe();
  assert(scm_calls==3 && scm_cmd[0]==1 && scm_cmd[1]==2 && scm_cmd[2]==6);
  assert(copy_calls==2 && zero_calls==0);
  READY_EARLY_ASSERT

  reset(); fail_load_copy=1; marble_modem_pas_probe();
  assert(scm_calls==3 && scm_cmd[0]==1 && scm_cmd[1]==2 && scm_cmd[2]==6);
  assert(copy_calls==3 && zero_calls==0);
  READY_EARLY_ASSERT

  reset(); fail_auth=1; marble_modem_pas_probe();
  assert(scm_calls==4 && scm_cmd[0]==1 && scm_cmd[1]==2 && scm_cmd[2]==5 && scm_cmd[3]==6);
  READY_AUTH_FAILURE_ASSERT
  puts("PASS: PAS4 INIT -> MEM_SETUP -> PT_LOAD/BSS -> AUTH, failure shutdown cleanup");
  return 0;
}
'''

ZERO_HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define EIO 5
typedef uintptr_t vm_offset_t;
typedef size_t vm_size_t;
#define SA_WIN (1u << 20)
#define PAGE_SIZE 0x4000u
static uint8_t window_bytes[SA_WIN + PAGE_SIZE];
static struct { uint64_t pa; uint32_t len; uint8_t snapshot[32]; } records[8];
static unsigned record_count;
static vm_offset_t sa_win_alloc(vm_size_t size) { assert(size<=sizeof(window_bytes)); return (vm_offset_t)window_bytes; }
static vm_offset_t sa_win_map(vm_offset_t win, uint64_t pa, vm_size_t size) {
  assert(size<=sizeof(window_bytes)); memset((void *)win,0xaa,size);
  records[record_count].pa=pa; records[record_count].len=(uint32_t)size; return win;
}
static void sa_win_free(vm_offset_t win, vm_size_t size) {
  (void)win; (void)size;
  unsigned index=record_count++;
  if (index<8) memcpy(records[index].snapshot,window_bytes,
      records[index].len<sizeof(records[index].snapshot)?records[index].len:sizeof(records[index].snapshot));
}
ZERO_FUNCTION
int main(void) {
  memset(records,0,sizeof(records)); record_count=0;
  memset(window_bytes,0xaa,sizeof(window_bytes));
  assert(sa_zero_phys(0x9dd40003ull,0x1001u)==0);
  assert(record_count==1);
  assert(records[0].pa==0x9dd40003ull && records[0].len==0x1001u);
  assert(records[0].snapshot[0]==0 && records[0].snapshot[31]==0);
  memset(records,0,sizeof(records)); record_count=0;
  assert(sa_zero_phys(0x90000000ull,0x1001u)==0);
  assert(record_count==1 && records[0].snapshot[0]==0 && records[0].snapshot[31]==0);
  puts("PASS: exact sa_zero_phys helper supports unaligned MDT BSS start/end");
  return 0;
}
'''


RESET_HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

static int modem, rb, adsp, query, resets, syncs, waits, bringup;
static char logbuf[512];
static void PE_parse_boot_argn(const char *key, void *out, size_t size) {
    assert(size == sizeof(int));
    int value = 0;
    if (!strcmp(key, "marblemodempas")) value = modem;
    else if (!strcmp(key, "marblereboot")) value = rb;
    else if (!strcmp(key, "marbleadsp")) value = adsp;
    else if (!strcmp(key, "marblepasq")) value = query;
    else if (!strcmp(key, "marbletime")) value = 1797981601;
    else assert(0);
    memcpy(out, &value, size);
}
static void marble_log_append(const char *s, int n) {
    assert(n > 0 && strlen(logbuf) + n < sizeof(logbuf));
    strncat(logbuf, s, (size_t)n);
}
static void marble_log_sync(void) { assert(*logbuf); syncs++; }
static void sa_wait(unsigned ms) {
    if (!waits) {
        assert(ms == 15000 && !syncs);
        assert(!strcmp(logbuf, "MARBLE MODEM ARM0406: pas=4 adsp=0 reboot=1 marbletime=1797981601 wait_ms=15000\n"));
    } else {
        assert(waits == 1 && ms == 100 && syncs == 1);
        assert(strstr(logbuf, "MARBLE MODEM RESET0406: PSCI SYSTEM_RESET marbletime=1797981601\n"));
    }
    waits++;
}
static void sa_pas_psci_reset(void) {
    assert(syncs == 1 && waits == (query ? 0 : 2));
    resets++;
}
static void sa_pas_query(int mode) { assert(mode == query); }
static int sa_pas_should_reset(int reboot) { return reboot == 1; }
READY_RESET_OBSERVER
RESET_HELPERS
static void worker(void) {
    int enabled = 0, pas_query = 0, reboot = 0;
    WORKER_DISPATCH
    bringup++;
out:
    return;
}
int main(void) {
    const int ids[] = {0, 4, 99};
    for (int i = 0; i < 3; i++)
    for (query = 0; query <= 1; query++)
    for (adsp = 0; adsp <= 1; adsp++)
    for (rb = 0; rb <= 2; rb++) {
        modem = ids[i];
        resets = syncs = waits = bringup = 0;
        logbuf[0] = 0;
        worker();
        int expected = rb == 1 && (query || (!adsp && modem == 4));
        assert(resets == expected && syncs == expected);
        assert(bringup == (!query && adsp));
        if (!expected) assert(!*logbuf && !waits);
        if (query && expected) assert(!strcmp(logbuf, "MARBLE PASQ1: PSCI SYSTEM_RESET after query\n"));
    }
    puts("PASS: 36 worker dispatch cases, modem timing, query isolation and reset order");
    return 0;
}
'''


READY_HOOK_DECLARATIONS = r'''
static unsigned ready_prepare_calls, ready_capture_calls, ready_phases[3];
static unsigned sa_modem_ready_auth;
static void sa_modem_ready_capture(unsigned phase) {
  assert(ready_capture_calls < 3);
  if (phase == 0) assert(scm_calls == 0 && copy_calls == 2 && !zero_calls);
  else if (phase == 1) assert(scm_calls == 2 && copy_calls == 3 && zero_calls == 2);
  else if (phase == 2) assert(scm_calls == 3 && !fail_auth && sa_modem_ready_auth == 1);
  else assert(0);
  ready_phases[ready_capture_calls++] = phase;
}
static void sa_modem_ready_prepare(void) {
  assert(selected_pas == 4 && scm_calls == 0 && copy_calls == 2);
  ready_prepare_calls++;
  sa_modem_ready_capture(0);
}
'''


def lifecycle_harness(block):
    """Mock new observation hooks while checking their PAS ordering."""
    ready = "sa_modem_ready_prepare" in block
    replacements = {
        "0405_FUNCTION": block,
        "READY_HOOK_DECLARATIONS": READY_HOOK_DECLARATIONS if ready else "",
        "READY_HOOK_RESET": ("ready_prepare_calls = ready_capture_calls = sa_modem_ready_auth = 0; "
                             "memset(ready_phases, 0xff, sizeof(ready_phases));") if ready else "",
        "READY_SUCCESS_ASSERT": ("assert(ready_prepare_calls == 1 && ready_capture_calls == 3 && "
                                 "ready_phases[0] == 0 && ready_phases[1] == 1 && ready_phases[2] == 2);") if ready else "",
        "READY_ASSIGN_SUCCESS_ASSERT": ("assert(ready_prepare_calls == 1 && ready_capture_calls == 3 && "
                                        "ready_phases[0] == 0 && ready_phases[1] == 1 && ready_phases[2] == 2);") if ready else "",
        "READY_PAS99_ASSERT": "assert(!ready_prepare_calls && !ready_capture_calls);" if ready else "",
        "READY_EARLY_ASSERT": ("assert(ready_prepare_calls == 1 && ready_capture_calls == 1 && "
                               "ready_phases[0] == 0 && !sa_modem_ready_auth);") if ready else "",
        "READY_AUTH_FAILURE_ASSERT": ("assert(ready_prepare_calls == 1 && ready_capture_calls == 2 && "
                                      "ready_phases[1] == 1 && !sa_modem_ready_auth);") if ready else "",
    }
    if "sa_modem_glink_prepare" in block:
        replacements["READY_HOOK_DECLARATIONS"] += r"""
static int sa_modem_active_requested = 1, sa_modem_glink_requested = 1;
static int sa_modem_active_prepared, sa_modem_glink_prepared;
static int stage, refuse;
static int sa_modem_active_prepare(void) {
  assert(!stage && !scm_calls && ready_prepare_calls == 1);
  stage = 1;
  if (!refuse) sa_modem_active_prepared = 1;
  return refuse == 1;
}
static int sa_modem_glink_prepare(void) {
  assert(stage == 1 && !scm_calls);
  stage = 2;
  if (!refuse) sa_modem_glink_prepared = 1;
  return refuse == 2;
}
"""
        replacements["READY_HOOK_RESET"] += " stage = 0; sa_modem_active_prepared = 0; sa_modem_glink_prepared = 0;"
        replacements["READY_SUCCESS_ASSERT"] += " assert(stage == 2);"
        replacements["READY_PAS99_ASSERT"] += " assert(!stage);"
        replacements["READY_AUTH_FAILURE_ASSERT"] += r"""
  for (refuse = 1; refuse <= 2; ++refuse) {
    reset(); marble_modem_pas_probe();
    assert(stage == refuse && !scm_calls && ready_capture_calls == 1);
  }
"""
    result = ("#define TEST_LOW 1\n" if "marblemodemlow" in block else "") + HARNESS
    for key, value in replacements.items():
        result = result.replace(key, value)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    text = args.source.read_text()
    start = text.index("void\nmarble_modem_pas_probe(void)")
    end = text.index("\nstatic void\nmarble_adsp_thread", start)
    block = text[start:end]
    block = block.replace('__asm__ volatile ("dsb sy" ::: "memory");', "test_dsb();")
    if "MARBLE MODEM MEMSETUP0405" not in block or "fail_shutdown:" not in block:
        raise SystemExit("PAS lifecycle block marker check failed")
    zero_start = text.index("static int\nsa_zero_phys(")
    zero_end = text.index("\n/* Read want bytes from physical pa", zero_start)
    zero_block = text[zero_start:zero_end]
    if "uint8_t misalign" not in zero_block:
        raise SystemExit("BSS zero helper lacks alignment-safe byte prefix")
    with tempfile.TemporaryDirectory(prefix="marble-pas-lifecycle-") as tmp:
        source = Path(tmp) / "test.c"
        exe = Path(tmp) / "test"
        source.write_text(lifecycle_harness(block))
        subprocess.run([
            "clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
            "-I", str(args.source.parent),
            str(source), "-o", str(exe),
        ], check=True)
        subprocess.run([str(exe)], check=True)

        zero_source = Path(tmp) / "test-zero.c"
        zero_exe = Path(tmp) / "test-zero"
        zero_source.write_text(ZERO_HARNESS.replace("ZERO_FUNCTION", zero_block))
        subprocess.run([
            "clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
            str(zero_source), "-o", str(zero_exe),
        ], check=True)
        subprocess.run([str(zero_exe)], check=True)

        if "MARBLE MODEM ARM0406:" not in text:
            if "MARBLE MODEM OBS0407:" in text:
                raise SystemExit("0407 observation source lacks the reset worker")
            print("PASS: legacy 0405 lifecycle source; no 0406 reset worker to exercise")
            return

        # Exercise the actual early returns. A boot flag or marker alone
        # cannot prove that the reset function is reached with ADSP off.
        helpers = text[text.index("static void\nsa_pas_reset_after_query(void)"):
                       text.index("/* Copy from a device mapping")]
        dispatch = text[text.index('(void)PE_parse_boot_argn("marblepasq"', end):
                        text.index('printf("MARBLE ADSP: ===== Q6 bring-up', end)]
        reset_source = Path(tmp) / "test-reset.c"
        reset_exe = Path(tmp) / "test-reset"
        reset_source.write_text(RESET_HARNESS.replace("RESET_HELPERS", helpers)
                                .replace("WORKER_DISPATCH", dispatch)
                                .replace("READY_RESET_OBSERVER", (
                                    "static void sa_modem_ready_observe(unsigned ms) { sa_wait(ms); }"
                                    if "sa_modem_ready_observe" in helpers else "")))
        subprocess.run([
            "clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
            str(reset_source), "-o", str(reset_exe),
        ], check=True)
        subprocess.run([str(reset_exe)], check=True)


if __name__ == "__main__":
    main()
