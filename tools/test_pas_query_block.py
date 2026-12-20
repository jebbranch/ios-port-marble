#!/usr/bin/env python3
"""Strict host tests for the exact bounded PASQ kernel helper block."""

from pathlib import Path
import argparse
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = Path(
    "/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/"
    "sensor-modem-0396-20261221/dxb/xnu/bsd/dev/marble_adsp.c"
)

HARNESS = r'''
#include <assert.h>
#include <stdarg.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define QCOM_SCM_INTERRUPTED 1ull
#define QCOM_SCM_V2_EBUSY ((uint64_t)-12)
static unsigned calls;
static int mode;
static uint64_t pending_fnid, pending_arg;
static char logbuf[4096];
static size_t loglen;
static uint64_t test_do(uint64_t fnid, uint32_t arginfo,
    uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3,
    uint64_t *a6, uint64_t *r1, uint64_t *r2);
#define sa_scm_do test_do
static void marble_log_sync(void) {}
static void marble_log_append(const char *s, int n) {
  size_t room = sizeof(logbuf) - loglen - 1;
  size_t copy = n > 0 && (size_t)n < room ? (size_t)n : room;
  memcpy(logbuf + loglen, s, copy); loglen += copy; logbuf[loglen] = 0;
}

/* Extracted unchanged from marble_adsp.c between PASQ1 markers. */
PASQ_BLOCK

static uint64_t test_do(uint64_t fnid, uint32_t arginfo,
    uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3,
    uint64_t *a6, uint64_t *r1, uint64_t *r2) {
  (void)arginfo; (void)a1; (void)a2; (void)a3;
  calls++;
  *r1 = 0; *r2 = 0;
  if (mode == 5) { *a6 = 0xabc; return QCOM_SCM_INTERRUPTED; }
  if (mode == 4 && calls == 2) {
    pending_fnid = fnid; pending_arg = a0; *a6 = 0x1234;
    return QCOM_SCM_INTERRUPTED;
  }
  if (fnid == 1) {
    if (mode != 4 || *a6 != 0x1234) return 0xffffffffffffffffull;
    fnid = pending_fnid; a0 = pending_arg;
  }
  if (fnid == 0x42000601ull) {
    if (mode == 2) return 0xffffffecull; /* transport errno */
    if (mode == 6) return QCOM_SCM_V2_EBUSY;
    if (mode == 7) return 2;              /* WAITQ_SLEEP -> bounded unknown */
    *r1 = mode == 3 ? 0 : 1;              /* INFO available result */
    return 0;
  }
  if (fnid == 0x42000207ull) {
    if (mode == 2) return 0xffffffecull;
    *r1 = a0 == 4 ? 1 : 0;                /* MPSS yes; SLPI no */
    return 0;
  }
  return 0xffffffffffffffffull;
}

int main(void) {
  mode = 1; calls = 0; sa_pas_query(1);
  assert(calls == 3);
  assert(strstr(logbuf, "support pas=4 supported=1"));
  assert(strstr(logbuf, "support pas=12 supported=0"));
  assert(strstr(logbuf, "done calls=3 supported=0x1 unknown=0"));
  assert(strstr(logbuf, "firmware=0"));
  assert(!sa_pas_should_reset(0));
  assert(sa_pas_should_reset(1));
  assert(!sa_pas_should_reset(2));

  memset(logbuf, 0, sizeof logbuf); loglen = calls = 0;
  mode = 3; sa_pas_query(1);
  assert(calls == 1 && strstr(logbuf, "unknown=0x3"));

  memset(logbuf, 0, sizeof logbuf); loglen = calls = 0;
  mode = 2; sa_pas_query(1);
  assert(calls == 1 && strstr(logbuf, "unknown=0x3"));

  memset(logbuf, 0, sizeof logbuf); loglen = calls = 0;
  mode = 6; sa_pas_query(1);
  assert(calls == 1 && strstr(logbuf, "unknown=0x3"));

  memset(logbuf, 0, sizeof logbuf); loglen = calls = 0;
  mode = 7; sa_pas_query(1);
  assert(calls == 1 && strstr(logbuf, "unknown=0x3"));

  memset(logbuf, 0, sizeof logbuf); loglen = calls = 0;
  mode = 4; sa_pas_query(1);
  assert(calls == 4 && strstr(logbuf, "calls=4 supported=0x1 unknown=0"));

  memset(logbuf, 0, sizeof logbuf); loglen = calls = 0;
  mode = 5; sa_pas_query(1);
  assert(calls == PASQ_MAX_CALLS);
  assert(strstr(logbuf, "calls=16 supported=0 unknown=0x3"));

  memset(logbuf, 0, sizeof logbuf); loglen = calls = 0;
  mode = 1; sa_pas_query(0);
  assert(calls == 0 && strstr(logbuf, "readonly=1"));
  puts("PASS: bounded PAS query transport, results, unknowns, continuation, and opt-in");
  return 0;
}
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    source_path = parser.parse_args().source
    text = source_path.read_text()
    start = text.index("/* PASQ1 BEGIN:")
    end = text.index("/* PASQ1 END */", start) + len("/* PASQ1 END */")
    block = text[start:end]
    if "static struct sa_pas_result\nsa_pas_query_call" not in block:
        raise SystemExit("PAS query block markers did not enclose expected code")
    with tempfile.TemporaryDirectory(prefix="marble-pasq-") as tmp:
        src = Path(tmp) / "test.c"
        exe = Path(tmp) / "test"
        src.write_text(HARNESS.replace("PASQ_BLOCK", block))
        subprocess.run(
            ["clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
             str(src), "-o", str(exe)],
            check=True,
        )
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
