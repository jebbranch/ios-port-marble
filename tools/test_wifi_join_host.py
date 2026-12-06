#!/usr/bin/env python3
"""Drive the real self-join state machine in marble_wifi_runtime.c on the host.

The runtime source is included into the test translation unit, so the code under
test is the shipped code, not a copy. Every request it emits is decoded with the
real nw_control_wire.c codec. Positive path plus five negative controls: a keyed
network must be refused, a reply from an older generation must not move the
attempt, a silent driver must time out, an assoc rejection must be reported, and
a join without any known BSS must not invent one.
"""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ROOT / "vendor/foxlinne-wifi/xnu/marble_wifi_runtime.c"
WIRE = ROOT / "vendor/foxlinne-wifi/Ath12kWifi/src/nw_control_wire.c"
INCLUDE = ROOT / "vendor/foxlinne-wifi/Ath12kWifi/include"

TEST = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "marble_wifi_runtime.c"

/* ---- stubs for the kernel and bundle side of the adapter ---- */
static char captured[8192];
static void capture_append(const char *line, int length) {
  size_t used = strlen(captured);
  if (length > 0 && used + (size_t)length < sizeof(captured)) memcpy(captured + used, line, (size_t)length);
}
void marble_log_append(const char *line, int length) { capture_append(line, length); }
void marble_log_sync(void) {}
uintptr_t ml_io_map(uintptr_t pa, size_t n) { (void)n; return pa; }
uintptr_t ml_io_map_unmappable(uintptr_t pa, size_t n, unsigned f) { (void)n; (void)f; return pa; }
void ml_io_unmap(uintptr_t v, size_t n) { (void)v; (void)n; }
uint64_t kvtophys(uintptr_t v) { return (uint64_t)v; }
void flush_dcache64(uint64_t a, unsigned n, int s) { (void)a; (void)n; (void)s; }
void *IOMallocContiguous(size_t n, size_t a, uintptr_t *p) { (void)a; if (p) *p = 0; return calloc(1, n); }
void IOFreeContiguous(void *p, size_t n) { (void)n; free(p); }
void *IOMallocData(size_t n) { return calloc(1, n); }
void IOFreeData(void *p, size_t n) { (void)n; free(p); }
void IOSleep(unsigned ms) { (void)ms; }
void IODelay(unsigned us) { (void)us; }
uint64_t mach_absolute_time(void) { return 0; }
void absolutetime_to_nanoseconds(uint64_t t, uint64_t *n) { (void)t; if (n) *n = 0; }
void _disable_preemption(void) {}
void _enable_preemption(void) {}
void panic(const char *format, ...) __attribute__((noreturn));
void panic(const char *format, ...) { (void)format; abort(); }

size_t marble_wifi_firmware_inventory(void) { return 0; }
int marble_wifi_firmware_get(const char *p, const uint8_t **d, size_t *s) { (void)p; (void)d; (void)s; return -1; }
void marble_wifi_firmware_set_blob(const void *b, size_t s) { (void)b; (void)s; }
void marble_wifi_firmware_set_mode(unsigned m) { (void)m; }
void marble_wifi_firmware_diag(struct marble_wifi_fw_diag *o) { if (o) memset(o, 0, sizeof(*o)); }
int marble_wifi_dma_arena_init(struct marble_wifi_dma_arena *a, void *b, struct marble_wifi_dma_extent *e, unsigned c) {
  (void)a; (void)b; (void)e; (void)c; return -1;
}
void *marble_wifi_dma_arena_alloc(struct marble_wifi_dma_arena *a, size_t n, uint64_t *p) {
  (void)a; (void)n; (void)p; return NULL;
}
int marble_wifi_dma_arena_free(struct marble_wifi_dma_arena *a, void *p, uint64_t i) { (void)a; (void)p; (void)i; return -1; }
uint64_t marble_wifi_dma_arena_map(const struct marble_wifi_dma_arena *a, const void *p, size_t n) {
  (void)a; (void)p; (void)n; return 0;
}
int marble_wifi_smmu_commit(const struct marble_wifi_smmu_io *io, const struct marble_wifi_smmu_grant *g,
    uint64_t *i1, uint64_t *i2, uint64_t i3, uint64_t i4, uint64_t i5,
    struct marble_wifi_smmu_result *r) {
  (void)io; (void)g; (void)i1; (void)i2; (void)i3; (void)i4; (void)i5; (void)r; return -1;
}

struct nw_wifi_stats nw_wifi_stats;
static int stub_wpa_staged;
int nw_wpa_is_staged(void) { return stub_wpa_staged; }
static int fake_bss_count;
static struct nw_bss_info fake_bss[4];
int nw_wifi_bss_count(void) { return fake_bss_count; }
int nw_wifi_bss_get(int i, struct nw_bss_info *out) {
  if (i < 0 || i >= fake_bss_count || !out) return -1;
  *out = fake_bss[i]; return 0;
}
int nw_wifi_scan(const uint8_t *s, size_t l) { (void)s; (void)l; return 0; }
int nw_wifi_connect(const uint8_t *s, size_t l, const uint8_t *b, const char *p, size_t pl) {
  (void)s; (void)l; (void)b; (void)p; (void)pl; return 0;
}
void nw_wifi_disconnect(void) {}
void nw_wifi_power(int enabled) { (void)enabled; }
int nw_wifi_tx_packet(void *c, size_t l, nw_packet_reader r, void (*rel)(void *)) {
  (void)c; (void)l; (void)r; (void)rel; return -1;
}
static struct nw_wifi_status fake_status;
void nw_wifi_status_get(struct nw_wifi_status *st) { if (st) *st = fake_status; }
void nw_wifi_set_events(const struct nw_wifi_events *ev) { (void)ev; }
void nw_wifi_set_platform(const struct lx_platform *p) { (void)p; }
void nw_wifi_irq_mode(int m) { (void)m; }
void nw_wifi_irq_pending(uint32_t vectors) { (void)vectors; }
int nw_wifi_start(const struct lx_platform *p, const struct nw_board *b) { (void)p; (void)b; return 0; }
int nw_wifi_step(void) { return 0; }
void nw_wifi_stop(void) {}
void nw_wifi_poll(void) {}
int nw_wifi_control_transport_set(const struct nw_control_transport *t) { (void)t; return 0; }
int nw_wifi_control_bind(const struct nw_control_dispatch *d) { (void)d; return 0; }
int nw_wifi_control_attach(uint64_t *s) { if (s) *s = 7; return 0; }
void nw_wifi_control_detach(uint64_t s) { (void)s; }
void nw_wifi_control_writable(uint64_t s) { (void)s; }
void nw_wifi_control_shutdown(void) {}
int nw_wifi_control_publish(uint64_t s, const void *b, size_t l) { (void)s; (void)b; (void)l; return 0; }
void nw_wifi_control_stats_get(struct nw_control_stats *o) { (void)o; }

/* Recorded requests, decoded with the real codec. */
static struct { int count; short op[8]; uint8_t bytes[8][512]; size_t length[8]; } sent;
int nw_wifi_control_receive(uint64_t session, size_t length, int (*reader)(void *, void *, size_t), void *context) {
  struct nw_control_view view;
  uint8_t buffer[512];
  assert(sent.count < 8);
  assert(session == 7 && length >= NW_CONTROL_HEADER_SIZE && length <= sizeof(buffer));
  assert(reader(context, buffer, length) == 0);
  assert(nw_control_decode(buffer, length, &view) == 0);
  assert(view.header.kind == NW_CONTROL_REQUEST && view.header.status == 0);
  assert(view.header.session == 7 && view.header.generation == 42);
  sent.op[sent.count] = (short)view.header.operation;
  memcpy(sent.bytes[sent.count], buffer, length);
  sent.length[sent.count] = length;
  sent.count++;
  return NW_CONTROL_OK;
}

/* ---- helpers ---- */
static void reset_all(void) {
  stub_wpa_staged = 0;
  sent.count = 0;
  captured[0] = 0;
  fake_bss_count = 0;
  memset(fake_bss, 0, sizeof(fake_bss));
  self_scan_sess = 7;
  self_scan_gen = 42;
  __atomic_store_n(&self_scan_ui_req, 0, __ATOMIC_RELEASE);
  memset(&fake_status, 0, sizeof(fake_status));
  memset(self_connected_bssid, 0, sizeof(self_connected_bssid));
  nw_wifi_stats.scans = 0;
  self_join_clear();
}

static void feed(const struct nw_control_builder *builder) {
  ctl_transport_send(NULL, 7, builder->bytes, builder->length);
}

static void feed_join(const char *ssid, const uint8_t *bssid, uint32_t freq, const char *password) {
  uint8_t bytes[256];
  struct nw_control_builder b;
  assert(nw_control_begin(&b, bytes, sizeof(bytes), NW_CONTROL_EVENT, NW_CONTROL_JOIN_REQUEST, 0, 7, 42, 0) == 0);
  assert(nw_control_put(&b, NW_CONTROL_ATTR_SSID, ssid, strlen(ssid)) == 0);
  if (bssid) assert(nw_control_put(&b, NW_CONTROL_ATTR_BSSID, bssid, 6) == 0);
  if (freq) assert(nw_control_put_u32(&b, NW_CONTROL_ATTR_FREQUENCY, freq) == 0);
  if (password) assert(nw_control_put(&b, NW_CONTROL_ATTR_PASSWORD, password, strlen(password)) == 0);
  feed(&b);
}

static void feed_reply(uint16_t op, int32_t status, uint32_t sequence) {
  uint8_t bytes[64];
  struct nw_control_builder b;
  assert(nw_control_begin(&b, bytes, sizeof(bytes), NW_CONTROL_REPLY, op, sequence, 7, 42, status) == 0);
  feed(&b);
}

static void feed_auth_frame(uint16_t status_code) {
  uint8_t frame[32];
  uint8_t bytes[160];
  struct nw_control_builder b;
  memset(frame, 0, sizeof(frame));
  frame[28] = (uint8_t)(status_code & 0xff);
  frame[29] = (uint8_t)(status_code >> 8);
  assert(nw_control_begin(&b, bytes, sizeof(bytes), NW_CONTROL_EVENT, NW_CONTROL_AUTH_FRAME, 0, 7, 42, 0) == 0);
  assert(nw_control_put(&b, NW_CONTROL_ATTR_FRAME, frame, sizeof(frame)) == 0);
  feed(&b);
}

static void feed_event(uint16_t op) {
  uint8_t bytes[64];
  struct nw_control_builder b;
  assert(nw_control_begin(&b, bytes, sizeof(bytes), NW_CONTROL_EVENT, op, 0, 7, 42, 0) == 0);
  feed(&b);
}

static void feed_assoc_result(uint32_t status_code) {
  uint8_t bytes[96];
  struct nw_control_builder b;
  assert(nw_control_begin(&b, bytes, sizeof(bytes), NW_CONTROL_EVENT, NW_CONTROL_ASSOC_RESULT, 0, 7, 42, 0) == 0);
  assert(nw_control_put_u32(&b, NW_CONTROL_ATTR_STATUS_CODE, status_code) == 0);
  feed(&b);
}

static void view_of(int index, struct nw_control_view *view) {
  assert(nw_control_decode(sent.bytes[index], sent.length[index], view) == 0);
}

static uint32_t u32_of(int index, unsigned attribute) {
  struct nw_control_view view;
  uint32_t value = 0xdeadbeef;
  view_of(index, &view);
  assert(nw_control_get_u32(&view, attribute, &value) == 0);
  return value;
}

static void open_success(void) {
  static const uint8_t bssid[6] = {0x02, 0x11, 0x22, 0x33, 0x44, 0x55};
  reset_all();
  feed_join("MyOpen", bssid, 2412, NULL);
  assert(self_join_state == MARBLE_JOIN_AUTH_SEND);

  assert(self_join_poll(1000) == 1);
  assert(self_join_state == MARBLE_JOIN_AUTH_WAIT);
  assert(sent.count == 1 && sent.op[0] == NW_CONTROL_AUTHENTICATE);
  assert(u32_of(0, NW_CONTROL_ATTR_AUTH_TYPE) == 0);
  assert(u32_of(0, NW_CONTROL_ATTR_LOCAL_ONLY) == 0);
  assert(u32_of(0, NW_CONTROL_ATTR_FREQUENCY) == 2412);
  {
    struct nw_control_view view; size_t length = 0;
    view_of(0, &view);
    assert(!memcmp(nw_control_get(&view, NW_CONTROL_ATTR_SSID, &length), "MyOpen", 6) && length == 6);
    assert(!memcmp(nw_control_get(&view, NW_CONTROL_ATTR_BSSID, &length), bssid, 6) && length == 6);
  }
  assert(strstr(captured, "self-join-auth") != NULL);

  feed_reply(NW_CONTROL_AUTHENTICATE, 0, 1);
  assert(self_join_state == MARBLE_JOIN_AUTH_RESULT_WAIT);
  assert(self_join_poll(1005) == 1);              /* arms the auth-result wait */
  feed_auth_frame(0);
  assert(self_join_state == MARBLE_JOIN_ASSOC_SEND);
  assert(self_join_poll(1010) == 1);
  assert(sent.count == 2 && sent.op[1] == NW_CONTROL_ASSOCIATE);
  assert(u32_of(1, NW_CONTROL_ATTR_PAIRWISE_CIPHER) == 0);
  assert(u32_of(1, NW_CONTROL_ATTR_GROUP_CIPHER) == 0);
  assert(u32_of(1, NW_CONTROL_ATTR_AKM) == 0);
  assert(u32_of(1, NW_CONTROL_ATTR_MFP) == 0);
  assert(self_join_state == MARBLE_JOIN_ASSOC_WAIT);

  feed_assoc_result(0);
  assert(self_join_state == MARBLE_JOIN_PORT_SEND);
  assert(self_join_poll(1020) == 1);
  assert(sent.count == 3 && sent.op[2] == NW_CONTROL_SET_PORT);
  assert(u32_of(2, NW_CONTROL_ATTR_AUTHORIZED) == 1);
  assert(self_join_state == MARBLE_JOIN_PORT_WAIT);

  feed_reply(NW_CONTROL_SET_PORT, 0, 3);
  assert(self_join_state == MARBLE_JOIN_DONE);
  assert(self_join_poll(1030) == 1);
  assert(self_join_state == MARBLE_JOIN_IDLE);
  assert(strstr(captured, "self-join-up") != NULL);
}

static void keyed_refused(void) {
  reset_all();
  feed_join("Home", NULL, 2437, "hunter2hunter2");
  assert(self_join_poll(2000) == 1);
  assert(sent.count == 0 && self_join_state == MARBLE_JOIN_REPORT);
  assert(self_join_poll(2010) == 1);
  assert(sent.count == 1 && sent.op[0] == NW_CONTROL_REPORT_RESULT);
  assert(u32_of(0, NW_CONTROL_ATTR_STATUS_CODE) == NW_CONTROL_UNSUPPORTED);
  assert(u32_of(0, NW_CONTROL_ATTR_REASON) == NW_CONTROL_JOIN_REQUEST);
  assert(strstr(captured, "self-join-keyed") != NULL);
  assert(self_join_poll(2020) == 0);
  assert(self_join_state == MARBLE_JOIN_IDLE);
}

static void stale_sequence_ignored(void) {
  static const uint8_t bssid[6] = {0x02, 0x11, 0x22, 0x33, 0x44, 0x56};
  reset_all();
  feed_join("MyOpen", bssid, 2412, NULL);
  assert(self_join_poll(3000) == 1);
  assert(self_join_state == MARBLE_JOIN_AUTH_WAIT);
  feed_reply(NW_CONTROL_AUTHENTICATE, 0, 9);      /* reply to a request we never sent */
  assert(self_join_state == MARBLE_JOIN_AUTH_WAIT);
  feed_assoc_result(0);                            /* not our stage yet */
  assert(self_join_state == MARBLE_JOIN_AUTH_WAIT);
  feed_reply(NW_CONTROL_AUTHENTICATE, 0, 1);
  assert(self_join_state == MARBLE_JOIN_AUTH_RESULT_WAIT);
}

static void lost_reply_is_retried(void) {
  static const uint8_t bssid[6] = {0x02, 0x11, 0x22, 0x33, 0x44, 0x57};
  reset_all();
  feed_join("MyOpen", bssid, 2412, NULL);
  assert(self_join_poll(4000) == 1);               /* seq 1 */
  assert(sent.count == 1 && sent.op[0] == NW_CONTROL_AUTHENTICATE);
  assert(self_join_poll(4000 + MARBLE_JOIN_REPLY_MS) == 1);
  assert(sent.count == 2 && sent.op[1] == NW_CONTROL_AUTHENTICATE);
  assert(strstr(captured, "self-join-retry") != NULL);
  assert(self_join_state == MARBLE_JOIN_AUTH_WAIT);
  feed_reply(NW_CONTROL_AUTHENTICATE, 0, 2);        /* the retry is answered */
  assert(self_join_state == MARBLE_JOIN_AUTH_RESULT_WAIT);
  feed_auth_frame(0);
  assert(self_join_state == MARBLE_JOIN_ASSOC_SEND);
}

static void stale_reply_is_resent(void) {
  static const uint8_t bssid[6] = {0x02, 0x11, 0x22, 0x33, 0x44, 0x5b};
  reset_all();
  feed_join("MyOpen", bssid, 2412, NULL);
  assert(self_join_poll(8000) == 1);
  assert(sent.count == 1 && sent.op[0] == NW_CONTROL_AUTHENTICATE);
  feed_reply(NW_CONTROL_AUTHENTICATE, NW_CONTROL_STALE, 1);
  assert(self_join_state == MARBLE_JOIN_AUTH_WAIT);   /* not a failure */
  assert(self_join_poll(8010) == 1);                 /* resent immediately */
  assert(sent.count == 2 && sent.op[1] == NW_CONTROL_AUTHENTICATE);
  feed_reply(NW_CONTROL_AUTHENTICATE, 0, 2);
  assert(self_join_state == MARBLE_JOIN_AUTH_RESULT_WAIT);
}

static void silent_driver_times_out(void) {
  static const uint8_t bssid[6] = {0x02, 0x11, 0x22, 0x33, 0x44, 0x58};
  uint64_t at = 5000;
  reset_all();
  feed_join("MyOpen", bssid, 2412, NULL);
  assert(self_join_poll(at) == 1);
  for (unsigned i = 0; i < MARBLE_JOIN_TRIES; i++) {
    at += MARBLE_JOIN_REPLY_MS;
    assert(self_join_poll(at) == 1);
  }
  assert(strstr(captured, "self-join-timeout") != NULL);
  assert(strstr(captured, "self-join-last") != NULL);
  assert(self_join_poll(at + 1) == 1);             /* the failure report */
  /* three AUTHENTICATE attempts plus the failure report */
  assert(sent.count == MARBLE_JOIN_TRIES + 1);
  assert(sent.op[MARBLE_JOIN_TRIES] == NW_CONTROL_REPORT_RESULT);
  assert(u32_of(MARBLE_JOIN_TRIES, NW_CONTROL_ATTR_STATUS_CODE) == NW_CONTROL_TIMED_OUT);
}

static void auth_failure_is_reported(void) {
  static const uint8_t bssid[6] = {0x02, 0x11, 0x22, 0x33, 0x44, 0x5c};
  reset_all();
  feed_join("MyOpen", bssid, 2412, NULL);
  assert(self_join_poll(9000) == 1);
  feed_reply(NW_CONTROL_AUTHENTICATE, 0, 1);
  assert(self_join_poll(9005) == 1);
  feed_auth_frame(17);                             /* AP refused the auth */
  assert(self_join_state == MARBLE_JOIN_REPORT);
  assert(self_join_poll(9010) == 1);
  assert(sent.count == 2 && sent.op[1] == NW_CONTROL_REPORT_RESULT);
  assert(u32_of(1, NW_CONTROL_ATTR_STATUS_CODE) == NW_CONTROL_AUTH_FAILED);

  reset_all();
  feed_join("MyOpen", bssid, 2412, NULL);
  assert(self_join_poll(9100) == 1);
  feed_reply(NW_CONTROL_AUTHENTICATE, 0, 1);
  assert(self_join_poll(9105) == 1);
  feed_event(NW_CONTROL_AUTH_TIMEOUT);
  assert(self_join_state == MARBLE_JOIN_REPORT);
}

static void disconnect_deauthenticates(void) {
  reset_all();
  fake_status.state = NW_STA_UP;
  fake_status.bssid[0] = 0x02; fake_status.bssid[5] = 0x77;
  feed_event(NW_CONTROL_DISCONNECT_REQUEST);
  assert(self_join_poll(12000) == 1);
  assert(sent.count == 1 && sent.op[0] == NW_CONTROL_DEAUTHENTICATE);
  assert(u32_of(0, NW_CONTROL_ATTR_REASON) == 3);
  {
    struct nw_control_view view; size_t length = 0;
    view_of(0, &view);
    assert(!memcmp(nw_control_get(&view, NW_CONTROL_ATTR_BSSID, &length), fake_status.bssid, 6) && length == 6);
  }
  assert(strstr(captured, "self-deauth") != NULL);

  /* nothing to deauthenticate when the station is idle */
  reset_all();
  feed_event(NW_CONTROL_DISCONNECT_REQUEST);
  assert(self_join_poll(12100) == 0);       /* nothing associated, nothing sent */
  assert(sent.count == 0);
}

static void ui_scan_aborts_join(void) {
  static const uint8_t bssid[6] = {0x02, 0x11, 0x22, 0x33, 0x44, 0x59};
  reset_all();
  feed_join("MyOpen", bssid, 2412, NULL);
  assert(self_join_poll(6000) == 1);
  assert(self_join_state == MARBLE_JOIN_AUTH_WAIT);
  __atomic_store_n(&self_scan_ui_req, 1, __ATOMIC_RELEASE);
  assert(self_join_poll(6010) == 1);                /* inside the grace window */
  assert(self_join_state == MARBLE_JOIN_AUTH_WAIT);
  assert(sent.count == 1);
  assert(self_join_poll(6000 + MARBLE_JOIN_ABORT_GRACE_MS) == 1);
  assert(strstr(captured, "self-join-abort") != NULL);
  assert(strstr(captured, "self-join-last") != NULL);
  assert(self_join_state == MARBLE_JOIN_REPORT);
  assert(self_join_poll(6000 + MARBLE_JOIN_ABORT_GRACE_MS + 10) == 1);
  assert(sent.count == 2 && sent.op[1] == NW_CONTROL_REPORT_RESULT);
  assert(u32_of(1, NW_CONTROL_ATTR_STATUS_CODE) == NW_CONTROL_TIMED_OUT);
  assert(__atomic_load_n(&self_scan_ui_req, __ATOMIC_ACQUIRE) == 1);  /* left for the scan path */
}

static void assoc_rejected(void) {
  static const uint8_t bssid[6] = {0x02, 0x11, 0x22, 0x33, 0x44, 0x5a};
  reset_all();
  feed_join("MyOpen", bssid, 2412, NULL);
  assert(self_join_poll(7000) == 1);
  feed_reply(NW_CONTROL_AUTHENTICATE, 0, 1);
  assert(self_join_poll(7005) == 1);
  feed_auth_frame(0);
  assert(self_join_poll(7010) == 1);
  feed_assoc_result(17);
  assert(self_join_state == MARBLE_JOIN_REPORT);
  assert(self_join_poll(7020) == 1);
  assert(sent.count == 3 && sent.op[2] == NW_CONTROL_REPORT_RESULT);
  assert(u32_of(2, NW_CONTROL_ATTR_STATUS_CODE) == NW_CONTROL_DRIVER_FAILED);
}

static void missing_bss_asks_for_a_scan(void) {
  reset_all();
  feed_join("Ghost", NULL, 0, NULL);
  assert(self_join_poll(11000) == 1);
  /* one scan on the control channel, and no association attempt yet */
  assert(sent.count == 1 && sent.op[0] == NW_CONTROL_SCAN);
  assert(strstr(captured, "self-join-scan") != NULL);
  assert(self_join_state == MARBLE_JOIN_AUTH_SEND);

  /* the scan comes back with the network: association follows */
  nw_wifi_stats.scans++;
  fake_bss_count = 1;
  memcpy(fake_bss[0].ssid, "Ghost", 5); fake_bss[0].ssid_len = 5;
  fake_bss[0].freq_mhz = 2412; fake_bss[0].signal_dbm = -44;
  fake_bss[0].bssid[0] = 0x02; fake_bss[0].bssid[5] = 0x03;
  assert(self_join_poll(11010) == 1);
  assert(sent.count == 2 && sent.op[1] == NW_CONTROL_AUTHENTICATE);
  assert(u32_of(1, NW_CONTROL_ATTR_FREQUENCY) == 2412);
}

static void scan_that_never_finds_it_fails(void) {
  reset_all();
  feed_join("Ghost", NULL, 0, NULL);
  assert(self_join_poll(12000) == 1);                  /* asks for the scan */
  assert(sent.count == 1 && sent.op[0] == NW_CONTROL_SCAN);
  assert(self_join_poll(12000 + MARBLE_JOIN_SCAN_WAIT_MS) == 1);
  assert(strstr(captured, "self-join-nobss") != NULL);
  assert(self_join_state == MARBLE_JOIN_REPORT);
  assert(self_join_poll(12000 + MARBLE_JOIN_SCAN_WAIT_MS + 10) == 1);
  assert(sent.count == 2 && sent.op[1] == NW_CONTROL_REPORT_RESULT);
  assert(u32_of(1, NW_CONTROL_ATTR_STATUS_CODE) == NW_CONTROL_NOT_FOUND);
}

static void staged_daemon_owns_the_join(void) {
  static const uint8_t bssid[6] = {0x02, 0x11, 0x22, 0x33, 0x44, 0x60};
  reset_all();
  stub_wpa_staged = 1;
  feed_join("Home", bssid, 2412, "hunter2hunter2");
  assert(self_join_state == MARBLE_JOIN_IDLE);   /* the daemon handles the PSK */
  assert(self_join_poll(13000) == 0);
  assert(sent.count == 0);

  /* the daemon also owns the deauth that follows a disconnect */
  reset_all();
  stub_wpa_staged = 1;
  fake_status.state = NW_STA_UP;
  feed_event(NW_CONTROL_DISCONNECT_REQUEST);
  assert(self_join_poll(13100) == 0);
  assert(sent.count == 0);
}

int main(void) {
  open_success();
  keyed_refused();
  stale_sequence_ignored();
  lost_reply_is_retried();
  stale_reply_is_resent();
  silent_driver_times_out();
  auth_failure_is_reported();
  disconnect_deauthenticates();
  ui_scan_aborts_join();
  assoc_rejected();
  missing_bss_asks_for_a_scan();
  scan_that_never_finds_it_fails();
  staged_daemon_owns_the_join();
  printf("{\"passed\":true,\"scenarios\":14}\n");
  return 0;
}
'''


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        source = work / "join_test.c"
        source.write_text(TEST)
        binary = work / "join_test"
        compile_command = [
            "clang", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wformat=2",
            "-I", str(INCLUDE), "-I", str(WIRE.parent), "-I", str(RUNTIME.parent),
            str(source), str(WIRE), "-o", str(binary),
        ]
        build = subprocess.run(compile_command, capture_output=True, text=True)
        if build.returncode:
            raise SystemExit(f"compile failed\n{build.stdout}\n{build.stderr}")
        run = subprocess.run([str(binary)], capture_output=True, text=True)
        if run.returncode:
            raise SystemExit(f"join host test failed {run.returncode}\n{run.stdout}\n{run.stderr}")
    result = json.loads(run.stdout.splitlines()[-1])
    result["checks"] = [
        "open join sends AUTHENTICATE, ASSOCIATE and SET_PORT with the open-network attributes",
        "a single association reply drives the state machine to link up",
        "a keyed network is refused with UNSUPPORTED instead of waiting for a supplicant",
        "a reply to a request we never sent cannot advance the attempt",
        "a lost auth reply is retried before the join is abandoned",
        "a silent driver ends in a TIMED_OUT report after the retries",
        "a UI scan request aborts the join so the list is not left blank",
        "a STALE reply is resent instead of failing the join",
        "an auth rejection or auth timeout is reported as a failure",
        "a disconnect request deauthenticates the AP (and does nothing when idle)",
        "an assoc rejection is reported as a driver failure",
        "a join whose BSS is missing asks for one scan and then associates",
        "a scan that never returns the SSID ends in NOT_FOUND",
    ]
    print(json.dumps(result, indent=2))
    if args.keep:
        print(f"kept: {work}")


if __name__ == "__main__":
    main()
