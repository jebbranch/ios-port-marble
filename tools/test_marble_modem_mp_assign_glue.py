#!/usr/bin/env python3
"""Exercise the production MP_ASSIGN write/readback and SMC glue offline."""

import argparse
from pathlib import Path
import subprocess
import tempfile


HARNESS = r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "marble_modem_mp_assign.h"

typedef uintptr_t vm_offset_t;
typedef size_t vm_size_t;
#define QCOM_SCM_INTERRUPTED 1ull
#define QCOM_SCM_V2_EBUSY ((uint64_t)-12)

static const uint32_t low_pa = 0xa8e10000u;
static uint8_t low_memory[0x290000];
static unsigned alloc_count, map_count, free_count, read_count;
static unsigned smc_count, waits, interrupt_once, busy_once;
static int alloc_failure, corrupt_readback;
static uint64_t smc_fnid[8], smc_args[8][4], smc_a6[8];
static uint32_t smc_arginfo[8];
static uint64_t return_x0, return_x1, return_x2;

static vm_offset_t sa_win_alloc(vm_size_t size) {
  assert(size == 0x8000);
  alloc_count++;
  return alloc_failure ? 0 : (vm_offset_t)low_memory;
}
static vm_offset_t sa_win_map(vm_offset_t window, uint64_t pa, vm_size_t size) {
  assert(window == (vm_offset_t)low_memory && size == MARBLE_MP_ASSIGN_ARGS_BYTES);
  assert(pa == (uint64_t)low_pa + MARBLE_MP_ASSIGN_ARGS_OFFSET);
  map_count++;
  return window + MARBLE_MP_ASSIGN_ARGS_OFFSET;
}
static void sa_win_free(vm_offset_t window, vm_size_t size) {
  assert(window == (vm_offset_t)low_memory && size == 0x8000);
  free_count++;
}
static int sa_read_phys(void *out, uint64_t pa, uint32_t length) {
  assert(pa == (uint64_t)low_pa + MARBLE_MP_ASSIGN_ARGS_OFFSET);
  assert(length == MARBLE_MP_ASSIGN_ARGS_BYTES);
  assert(map_count == 1 && free_count == 1);
  read_count++;
  memcpy(out, low_memory + MARBLE_MP_ASSIGN_ARGS_OFFSET, length);
  if (corrupt_readback) ((uint8_t *)out)[0x80] ^= 1;
  return 0;
}
static uint64_t sa_scm_do(uint64_t fnid, uint32_t arginfo,
    uint64_t x2, uint64_t x3, uint64_t x4, uint64_t x5,
    uint64_t *a6, uint64_t *r1, uint64_t *r2) {
  unsigned i = smc_count++;
  assert(i < 8);
  smc_fnid[i] = fnid; smc_arginfo[i] = arginfo;
  smc_args[i][0] = x2; smc_args[i][1] = x3;
  smc_args[i][2] = x4; smc_args[i][3] = x5; smc_a6[i] = *a6;
  *r1 = return_x1; *r2 = return_x2;
  if (interrupt_once) { interrupt_once = 0; *a6 = 0x12345678u; return QCOM_SCM_INTERRUPTED; }
  if (busy_once) { busy_once = 0; *a6 = 0x87654321u; return QCOM_SCM_V2_EBUSY; }
  return return_x0;
}
static void sa_wait(unsigned ms) { assert(ms == 5); waits++; }

RAW_RETRY
WRITE_PHYS
ASSIGN_HELPER

static void reset_case(void) {
  memset(low_memory, 0xa5, sizeof(low_memory));
  alloc_count=map_count=free_count=read_count=smc_count=waits=0;
  interrupt_once=busy_once=alloc_failure=corrupt_readback=0;
  return_x0=return_x1=return_x2=0;
  memset(smc_fnid, 0, sizeof(smc_fnid));
  memset(smc_arginfo, 0, sizeof(smc_arginfo));
  memset(smc_args, 0, sizeof(smc_args));
  memset(smc_a6, 0, sizeof(smc_a6));
}

static void check_wire_call(unsigned i) {
  assert(smc_fnid[i] == MARBLE_MP_ASSIGN_FNID);
  assert(smc_arginfo[i] == MARBLE_MP_ASSIGN_ARGINFO);
  assert(smc_args[i][0] == (uint64_t)low_pa + 0x4040);
  assert(smc_args[i][1] == 16);
  assert(smc_args[i][2] == (uint64_t)low_pa + 0x4000);
  assert(smc_args[i][3] == (uint64_t)low_pa + 0x40c0);
}

int main(void) {
  reset_case();
  assert(sa_modem_assign_shared(low_pa) == 0);
  assert(alloc_count == 1 && map_count == 1 && free_count == 1 && read_count == 1);
  assert(smc_count == 1 && waits == 0);
  check_wire_call(0);

  reset_case(); interrupt_once = 1;
  assert(sa_modem_assign_shared(low_pa) == 0);
  assert(smc_count == 2 && waits == 0 && smc_a6[1] == 0x12345678u);
  check_wire_call(0);
  assert(smc_fnid[1] == 1 && smc_arginfo[1] == MARBLE_MP_ASSIGN_ARGINFO);
  assert(smc_args[1][0] == smc_args[0][0] && smc_args[1][1] == smc_args[0][1] &&
      smc_args[1][2] == smc_args[0][2] && smc_args[1][3] == smc_args[0][3]);

  reset_case(); busy_once = 1;
  assert(sa_modem_assign_shared(low_pa) == 0);
  assert(smc_count == 2 && waits == 1 && smc_a6[1] == 0);
  check_wire_call(0); check_wire_call(1);

  reset_case(); return_x0 = (uint64_t)-13;
  assert(sa_modem_assign_shared(low_pa) == EIO);
  assert(smc_count == 1 && read_count == 1);
  check_wire_call(0);

  reset_case(); return_x1 = 1;
  assert(sa_modem_assign_shared(low_pa) == EIO);
  assert(smc_count == 1 && read_count == 1);

  reset_case(); corrupt_readback = 1;
  assert(sa_modem_assign_shared(low_pa) == EIO);
  assert(smc_count == 0 && read_count == 1);

  reset_case(); alloc_failure = 1;
  assert(sa_modem_assign_shared(low_pa) == EIO);
  assert(smc_count == 0 && read_count == 0 && free_count == 0);

  puts("PASS: MP_ASSIGN physical argument readback, x2-x5 ABI, A6 resume, EBUSY and fail-closed behavior");
  return 0;
}
'''


def extract(text, start, end):
    begin = text.index(start)
    finish = text.index(end, begin)
    return text[begin:finish]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True,
                        help="path to the XNU bsd/dev source directory")
    args = parser.parse_args()
    dev = args.source
    source = (dev / "marble_adsp.c").read_text()
    retry = extract(source, "static uint64_t\nsa_scm_retry64_fnid(",
                    "\nstatic uint64_t\nsa_scm_retry64(")
    write = extract(source, "static int\nsa_write_phys(",
                    "\nstatic int\nsa_modem_assign_call_equal(")
    assign = extract(source, "static int\nsa_modem_assign_call_equal(",
                     "\n/* Read-only MPSS SMP2P observation.")
    write = write.replace('__asm__ volatile("dsb sy" ::: "memory");',
                          '__atomic_thread_fence(__ATOMIC_SEQ_CST);')
    result = (HARNESS.replace("RAW_RETRY", retry)
              .replace("WRITE_PHYS", write)
              .replace("ASSIGN_HELPER", assign))
    with tempfile.TemporaryDirectory(prefix="marble-mp-assign-glue-") as tmp:
        cfile = Path(tmp) / "test.c"
        exe = Path(tmp) / "test"
        cfile.write_text(result)
        command = ["clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
                   "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                   "-I", str(dev), str(cfile), str(dev / "marble_modem_mp_assign.c"),
                   "-o", str(exe)]
        subprocess.run(command, check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
