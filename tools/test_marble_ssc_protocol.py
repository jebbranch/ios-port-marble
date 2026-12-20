#!/usr/bin/env python3
"""Strict, sanitizer-backed host tests for the imported SSC wire codec."""

from pathlib import Path
import subprocess
import tempfile


ROOT = Path(__file__).resolve().parents[1]
PKG = ROOT / "vendor" / "foxlinne-ssc"

HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "MarbleSsc.h"

static unsigned callbacks;
static void report_cb(void *ctx, MarbleSscSuid suid, uint32_t id,
                      uint64_t ticks, const uint8_t *payload, size_t length) {
  (void)ctx;
  assert(suid.low == 0x1122334455667788ULL);
  assert(suid.high == 0x8877665544332211ULL);
  assert(id == 7 && ticks == 0x1020304050607080ULL);
  assert(length == 2 && payload[0] == 8 && payload[1] == 1);
  callbacks++;
}

static void put16(uint8_t *p, uint16_t v) {
  p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8);
}
static void put32(uint8_t *p, uint32_t v) {
  for (unsigned i = 0; i < 4; i++) p[i] = (uint8_t)(v >> (8 * i));
}
static void put64(uint8_t *p, uint64_t v) {
  for (unsigned i = 0; i < 8; i++) p[i] = (uint8_t)(v >> (8 * i));
}

int main(void) {
  uint8_t packet[512] = {0};
  MarbleSscQmi msg;
  int n = marble_ssc_encode_suid_lookup("accelerometer", 7, packet, sizeof packet);
  assert(n > 7 && packet[0] == 0 && packet[1] == 7 && packet[3] == 0x20);
  assert(marble_ssc_parse_qmi(packet, (size_t)n, &msg) == 0);
  assert(msg.transaction == 7 && msg.message == MARBLE_SSC_MSG_CONTROL);
  uint16_t tl = 0;
  const uint8_t *v = marble_ssc_qmi_tlv(&msg, 1, &tl);
  assert(v && tl > 20);
  assert(marble_ssc_encode_suid_lookup("accelerometer", 7, packet, 7) < 0);
  assert(marble_ssc_parse_qmi(packet, (size_t)n - 1, &msg) < 0);
  packet[5]++;
  assert(marble_ssc_parse_qmi(packet, (size_t)n, &msg) < 0);

  MarbleSscSuid suid = { 0x1122334455667788ULL, 0x8877665544332211ULL };
  n = marble_ssc_encode_attr_request(suid, 8, packet, sizeof packet);
  assert(n > 7 && marble_ssc_parse_qmi(packet, (size_t)n, &msg) == 0);
  assert(msg.transaction == 8 && msg.message == MARBLE_SSC_MSG_CONTROL);
  assert(marble_ssc_encode_enable((MarbleSscSuid){0, 0}, 0, 9,
                                  packet, sizeof packet) < 0);

  const uint8_t suid_event[] = {
    0x0a, 0x08, 'a','c','c','e','l','e','r','o',
    0x12, 0x12, 0x09, 0x88,0x77,0x66,0x55,0x44,0x33,0x22,0x11,
    0x11,0x11,0x22,0x33,0x44,0x55,0x66,0x77,0x88
  };
  MarbleSscSuidEvent se;
  assert(marble_ssc_decode_suid_event(suid_event, sizeof suid_event, &se) == 0);
  assert(se.count == 1 && !strcmp(se.data_type, "accelero"));
  assert(se.suids[0].low == 0x1122334455667788ULL);
  assert(marble_ssc_decode_suid_event(suid_event, sizeof suid_event - 1, &se) < 0);
  const uint8_t duplicate_type[] = {0x0a, 3, 'a','b','c', 0x0a, 1, 'd'};
  assert(marble_ssc_decode_suid_event(duplicate_type, sizeof duplicate_type, &se) < 0);

  const uint8_t std_event[] = {
    0x0a, 12, 0x00,0x00,0x80,0x3f, 0x00,0x00,0x00,0xc0,
    0x00,0x00,0xc0,0x7f, 0x10, 2
  };
  MarbleSscStdEvent sample;
  assert(marble_ssc_decode_std_event(std_event, sizeof std_event, &sample) == 0);
  assert(sample.count == 3 && sample.total_count == 3);
  assert(sample.valid[0] && sample.value_milli[0] == 1000);
  assert(sample.valid[1] && sample.value_milli[1] == -2000);
  assert(!sample.valid[2] && sample.has_accuracy && sample.accuracy == 2);
  assert(marble_ssc_decode_std_event(std_event, sizeof std_event - 1, &sample) < 0);
  int64_t milli;
  assert(marble_ssc_f32_bits_to_milli(0x7fc00000, &milli) < 0);
  assert(marble_ssc_f32_bits_to_milli(0x7f800000, &milli) < 0);

  const uint8_t prox[] = {0x08, 0x01, 0x10, 0x2a, 0x18, 0x03};
  MarbleSscProxEvent pe;
  assert(marble_ssc_decode_prox_event(prox, sizeof prox, &pe) == 0);
  assert(pe.has_near && pe.near == 1 && pe.distance == 42);
  const uint8_t bad_prox[] = {0x08, 0x02};
  assert(marble_ssc_decode_prox_event(bad_prox, sizeof bad_prox, &pe) < 0);

  /* QMI REPORT_LARGE: one source SUID and one id/timestamp/payload event. */
  uint8_t report[64] = {0};
  report[0] = 4; put16(report + 1, 11);
  put16(report + 3, MARBLE_SSC_MSG_REPORT_LARGE);
  put16(report + 5, 45);
  report[7] = 2; put16(report + 8, 42);
  put16(report + 10, 40);
  report[12] = 0x0a; report[13] = 18; /* source SUID */
  report[14] = 0x09; put64(report + 15, suid.low);
  report[23] = 0x11; put64(report + 24, suid.high);
  report[32] = 0x12; report[33] = 18; /* nested event */
  report[34] = 0x0d; put32(report + 35, 7);
  report[39] = 0x11; put64(report + 40, 0x1020304050607080ULL);
  report[48] = 0x1a; report[49] = 2; report[50] = 8; report[51] = 1;
  assert(marble_ssc_parse_qmi(report, 52, &msg) == 0);
  callbacks = 0;
  assert(marble_ssc_decode_report(&msg, report_cb, NULL) == 1);
  assert(callbacks == 1);
  assert(marble_ssc_parse_qmi(report, 51, &msg) < 0);
  puts("PASS SSC QMI, SUID, report, samples, proximity, and malformed bounds");
  return 0;
}
'''


def main():
    with tempfile.TemporaryDirectory(prefix="marble-ssc-") as tmp:
        src = Path(tmp) / "test.c"
        exe = Path(tmp) / "test"
        src.write_text(HARNESS)
        subprocess.run(
            ["clang", "-std=c11", "-Wall", "-Wextra", "-Wformat=2", "-Werror",
             "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
             "-I", str(PKG), str(src), str(PKG / "MarbleSsc.c"), "-o", str(exe)],
            check=True,
        )
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    main()
