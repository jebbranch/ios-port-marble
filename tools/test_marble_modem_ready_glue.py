#!/usr/bin/env python3
"""Exercise MPSS passive observation and the live SMP2P/GLINK glue on a mock bus."""

import argparse
from pathlib import Path
import platform
import re
import subprocess
import tempfile


HARNESS = r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef uintptr_t vm_offset_t;
typedef size_t vm_size_t;
#define VM_PROT_READ 1
#define VM_PROT_WRITE 2
#define VM_WIMG_IO 7
#define PAGE_SIZE 0x4000u
static const void *kernel_pmap = (void *)1;
MODEM_HEADERS

static int enabled, adsp, reboot, pas = 4, fail_alloc;
static unsigned allocs, maps, removes, frees, snapshots, waits, wait_total;
static unsigned track_inits, track_samples, reset_calls, syncs;
static unsigned timeline, summary_event, free_event, reset_event;
static _Alignas(uint32_t) uint8_t smem_bytes[0x200000];
static int active, glink;
#ifdef TEST_ACTIVE
static uint32_t mutex_page[PAGE_SIZE / 4], ipcc_page[PAGE_SIZE / 4];
static unsigned mmio_maps, mmio_frees;
static void poll_peer(void);
#endif
static char logbuf[65536];

static int PE_parse_boot_argn(const char *key, void *out, size_t size) {
  int value = 0;
  assert(size == sizeof(int));
  if (!strcmp(key, "marblemodemready")) value = enabled;
  else if (!strcmp(key, "marblemodemactive")) value = active;
  else if (!strcmp(key, "marblemodemglink")) value = glink;
  else if (!strcmp(key, "marbleadsp")) value = adsp;
  else if (!strcmp(key, "marblereboot")) value = reboot;
  else if (!strcmp(key, "marblemodempas")) value = pas;
  else if (!strcmp(key, "marbletime")) value = 1797981601;
  else assert(0);
  memcpy(out, &value, size);
  return 1;
}
static vm_offset_t sa_win_alloc(vm_size_t size) {
  allocs++;
#ifdef TEST_ACTIVE
  if (size == PAGE_SIZE) {
    assert(active && (allocs == 2 || allocs == 3));
    return (vm_offset_t)(allocs == 2 ? mutex_page : ipcc_page);
  }
#endif
  assert(size == sizeof(smem_bytes) && allocs == 1);
  return fail_alloc ? 0 : (vm_offset_t)smem_bytes;
}
#ifdef TEST_ACTIVE
static vm_offset_t sa_win_map(vm_offset_t win, uint64_t pa, vm_size_t size) {
  assert(active && size == 0x1000 && mmio_maps < 2);
  if (pa == 0x1f43000u) assert(win == (vm_offset_t)mutex_page);
  else assert(pa == 0xed18000u && win == (vm_offset_t)ipcc_page);
  mmio_maps++;
  return win;
}
#endif
static void pmap_remove(const void *pmap, vm_offset_t start, vm_offset_t end) {
  assert(pmap == kernel_pmap && start == (vm_offset_t)smem_bytes);
  assert(end - start == sizeof(smem_bytes));
  removes++;
}
static vm_offset_t pmap_map(vm_offset_t va, vm_offset_t start, vm_offset_t end,
    int prot, unsigned flags) {
  assert(va == (vm_offset_t)smem_bytes && start == 0x80900000ull && end == 0x80b00000ull);
  assert(prot == (VM_PROT_READ | (active ? VM_PROT_WRITE : 0)) && flags == VM_WIMG_IO);
  assert(removes == 1 && maps == 0);
  maps++;
  return va;
}
static void sa_win_free(vm_offset_t va, vm_size_t size) {
  assert(summary_event && !reset_event);
#ifdef TEST_ACTIVE
  if (size == PAGE_SIZE) {
    assert(active && (va == (vm_offset_t)mutex_page || va == (vm_offset_t)ipcc_page));
    mmio_frees++;
    return;
  }
#endif
  assert(va == (vm_offset_t)smem_bytes && size == sizeof(smem_bytes));
  frees++;
  free_event = ++timeline;
}
static void marble_log_append(const char *line, int length) {
  size_t before = strlen(logbuf);
  assert(length > 0 && length < 240 && before + (size_t)length < sizeof(logbuf));
  memcpy(logbuf + before, line, (size_t)length);
  logbuf[before + (size_t)length] = 0;
  if (strstr(line, "MARBLE MODEM READY0407:")) summary_event = ++timeline;
  if (strstr(line, "MARBLE MODEM RESET0406:")) {
    assert(enabled != 1 || summary_event);
    assert(!maps || frees == 1);
    reset_event = ++timeline;
  }
}
static void marble_log_sync(void) {
  assert(reset_event && !syncs);
  syncs++;
}
static void sa_wait(unsigned ms) {
  assert(ms > 0 && ms <= 15000);
  if (syncs) {
    assert(ms == 100 && reset_event);
  } else if (enabled == 1 && !adsp && reboot == 1) {
    assert(ms == 100 && !summary_event && !reset_event);
#ifdef TEST_ACTIVE
    if (glink) poll_peer();
#endif
  } else {
    assert(ms == 15000 && waits == 0 && !reset_event);
  }
  waits++;
  wait_total += ms;
}
static void sa_pas_psci_reset(void) {
  assert(syncs == 1 && reset_event);
  if (enabled == 1 && !adsp && reboot == 1) {
    assert(waits == 151 && wait_total == 15100 && summary_event < reset_event);
    if (maps) assert(summary_event < free_event && free_event < reset_event);
  } else {
    assert(waits == 2 && wait_total == 15100);
  }
  reset_calls++;
}

int marble_modem_ready_snapshot(const marble_smem_t *smem,
    marble_modem_ready_snapshot_t *snap) {
  assert(smem->base == smem_bytes && smem->size == sizeof(smem_bytes));
  assert(maps == 1 && !frees);
  memset(snap, 0, sizeof(*snap));
  snap->part_offset = 0x1000;
  snap->part_size = 0x1000;
  snap->cacheline = 32;
  snap->uncached_free = 0x400;
  snap->cached_free = 0x1000;
  snap->item_offset = 0x1040;
  snap->item_size = 340;
  snap->header[0] = 0x504d5324;
  snap->header[1] = 1;
  snap->header[2] = 1;
  snap->header[3] = 0x10010;
  snap->index = 0;
  snap->value = snapshots >= 2 ? MARBLE_MODEM_READY_BIT : 0;
  if (active && waits >= 10) snap->value |= 4u; /* defer handover */
  snapshots++;
  return 0;
}
void marble_modem_ready_track_init(marble_modem_ready_track_t *track,
    const marble_modem_ready_snapshot_t *snap) {
  assert(snapshots == 2 && !waits && !track_inits);
  memset(track, 0, sizeof(*track));
  track->saw_clear = !(snap->value & MARBLE_MODEM_READY_BIT);
  track_inits++;
}
void marble_modem_ready_track_sample(marble_modem_ready_track_t *track,
    const marble_modem_ready_snapshot_t *snap) {
  assert(track_inits == 1 && (snap->value & MARBLE_MODEM_READY_BIT));
  track->samples++;
  track->valid_samples++;
  track->fresh_ready = 1;
  track_samples++;
}

READY_GLUE
RESET_HELPER

static void reset_test(void) {
  enabled = adsp = active = glink = fail_alloc = 0;
  reboot = 1;
  pas = 4;
  allocs = maps = removes = frees = snapshots = waits = wait_total = 0;
  track_inits = track_samples = reset_calls = syncs = 0;
  timeline = summary_event = free_event = reset_event = 0;
  memset(logbuf, 0, sizeof(logbuf));
  memset(smem_bytes, 0xa5, sizeof(smem_bytes));
  sa_modem_smem_win = 0;
  memset(&sa_modem_smem, 0, sizeof(sa_modem_smem));
  memset(&sa_modem_ready_track, 0, sizeof(sa_modem_ready_track));
  memset(&sa_modem_ready_last, 0, sizeof(sa_modem_ready_last));
  sa_modem_ready_requested = sa_modem_ready_auth = sa_modem_ready_seq = 0;
}
static void verify_smem_unchanged(void) {
  for (size_t i = 0; i < sizeof(smem_bytes); i++) assert(smem_bytes[i] == 0xa5);
}
#ifdef TEST_ACTIVE
#include "marble_modem_glue_peer.h"
#endif
int main(void) {
  /* Gate-off and invalid combinations never map or read shared memory. */
  for (int gate = 0; gate <= 2; gate += 2) {
    reset_test();
    enabled = gate;
    sa_modem_ready_prepare();
    assert(!allocs && !maps && !snapshots && !*logbuf && !sa_modem_ready_requested);
    sa_modem_reset_if_requested(0);
    assert(reset_calls == 1 && !frees);
    verify_smem_unchanged();
  }
  reset_test(); enabled = 1; adsp = 1;
  sa_modem_ready_prepare();
  assert(!allocs && !maps && !snapshots && !sa_modem_ready_requested);
  reset_test(); enabled = 1; reboot = 0;
  sa_modem_ready_prepare();
  assert(!allocs && !maps && !snapshots && !sa_modem_ready_requested);

  /* Successful AUTH preserves three phases then polls in the reset wait. */
  reset_test(); enabled = 1;
  sa_modem_ready_prepare();
  assert(allocs == 1 && maps == 1 && removes == 1 && snapshots == 1 && !waits);
  assert(strstr(logbuf, "LOC0407: phase=0 seq=0"));
  sa_modem_ready_capture(1);
  assert(strstr(logbuf, "LOC0407: phase=1 seq=1") && track_inits == 1);
  sa_modem_ready_auth = 1;
  sa_modem_ready_capture(2);
  assert(strstr(logbuf, "LOC0407: phase=2 seq=2") && track_samples == 1);
  sa_modem_reset_if_requested(0);
  assert(snapshots == 153 && track_samples == 151 && sa_modem_ready_seq == 153);
  assert(strstr(logbuf, "READY0407: samples=151 valid=151 clear=1 fresh=1 fatal=0 auth=1 interval_ms=100 window_ms=15000"));
  assert(reset_calls == 1 && frees == 1 && !sa_modem_smem_win && !sa_modem_smem.base);
  verify_smem_unchanged();

  /* Failed INIT/AUTH still waits, reports and releases an existing mapping. */
  reset_test(); enabled = 1;
  sa_modem_ready_prepare();
  sa_modem_reset_if_requested(0);
  assert(snapshots == 1 && track_samples == 0 && frees == 1 && reset_calls == 1);
  assert(strstr(logbuf, "READY0407: samples=0 valid=0 clear=0 fresh=0 fatal=0 auth=0"));
  verify_smem_unchanged();

  /* VA exhaustion is explicit and never prevents the automatic reset. */
  reset_test(); enabled = 1; fail_alloc = 1;
  sa_modem_ready_prepare();
  assert(allocs == 1 && !maps && !snapshots && strstr(logbuf, "map_rc=12"));
  sa_modem_reset_if_requested(0);
  assert(reset_calls == 1 && !frees && !snapshots);
  verify_smem_unchanged();
  puts("PASS: 0407 gates, read-only mapping, phases, 150 polls, summary/unmap/reset order and allocation failure");
#ifdef TEST_ACTIVE
  test_active_glue();
#endif
  return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    args = parser.parse_args()
    path = args.source
    if path.is_dir():
        path = path / "bsd/dev/marble_adsp.c"
    dev = path.parent
    text = path.read_text()
    start = text.index("static vm_offset_t sa_modem_smem_win;")
    end = text.index("/* MPSS PAS lifecycle.", start)
    glue = text[start:end]
    # Native arm64 tests retain the real barriers. Only the instruction is
    # substituted on other architectures, never the MMIO store or its offset.
    if platform.machine().lower() not in ("arm64", "aarch64"):
        glue = glue.replace('__asm__ volatile("dsb sy" ::: "memory")',
                            '__atomic_thread_fence(__ATOMIC_SEQ_CST)')
    start = text.index("static void\nsa_modem_reset_if_requested(")
    end = text.index("/* Copy from a device mapping", start)
    reset = text[start:end]
    headers = re.findall(r'^#include "(?:marble_modem_\w+|QcomQrtr)\.h"', text, re.M)
    sources = []
    if "sa_modem_active_ring(" in glue:
        headers.insert(0, "#define TEST_ACTIVE 1")
        sources = [str(dev / name) for name in (
            "marble_qcom_ipc.c", "marble_modem_active.c", "marble_modem_glink.c",
            "QcomGlink.c", "QcomQrtr.c",
        )]
    result = HARNESS.replace("MODEM_HEADERS", "\n".join(headers)).replace("READY_GLUE", glue)
    result = result.replace("RESET_HELPER", reset)
    with tempfile.TemporaryDirectory(prefix="marble-ready-glue-") as tmp:
        source = Path(tmp) / "test.c"
        exe = Path(tmp) / "test"
        source.write_text(result)
        command = ["clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror"]
        command += ["-I", str(dev), "-I", str(Path(__file__).resolve().parent / "tests")]
        subprocess.run([*command, "-fsyntax-only", str(source), *sources], check=True)
        subprocess.run([*command, "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                        str(source), *sources, "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
