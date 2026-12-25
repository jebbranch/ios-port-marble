/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "marble_modem_dms.h"

static QcomQrtr q;
static marble_modem_dms_t d;
static uint8_t tx[512], rx[128];
static unsigned sent, refuse;
static uint32_t txlen;

static void put32(uint8_t *p, uint32_t v)
{
    for (unsigned i = 0; i < 4; ++i) p[i] = (uint8_t)(v >> (8 * i));
}
static int capture(void *ctx, const uint8_t *packet, uint32_t n)
{
    (void)ctx;
    if (refuse) return -1;
    assert(n <= sizeof(tx));
    memcpy(tx, packet, n);
    txlen = n;
    ++sent;
    return 0;
}
static void deliver(uint32_t n)
{
    assert(qcom_qrtr_receive(&q, rx, n) == 0);
    marble_modem_dms_observe(&d, &q, rx, n);
}
static void control(uint32_t type, uint32_t svc, uint32_t inst, uint32_t node, uint32_t port)
{
    memset(rx, 0, sizeof(rx));
    put32(rx, 1); put32(rx + 4, type);
    put32(rx + 12, QCOM_QRTR_PORT_CTRL); put32(rx + 20, 20);
    put32(rx + 24, 1); put32(rx + 28, QCOM_QRTR_PORT_CTRL);
    put32(rx + 32, type); put32(rx + 36, svc); put32(rx + 40, inst);
    put32(rx + 44, node); put32(rx + 48, port);
    deliver(52);
}
static void start(void)
{
    marble_modem_dms_reset(&d);
    qcom_qrtr_init(&q, 1, capture, NULL);
    qcom_qrtr_start(&q);
    control(QCOM_QRTR_HELLO, 0, 0, 0, 0);
    control(QCOM_QRTR_NEW_SERVER, 2, 1, 0, 77);
    marble_modem_dms_poll(&d, &q);
    assert(d.sent && !d.matched && d.port == 77 && d.txn && !q.local_count);
}
static void reply(void)
{
    const uint8_t body[] = {2, (uint8_t)d.txn, (uint8_t)(d.txn >> 8), 0x2d, 0, 11, 0,
                            2, 4, 0, 0, 0, 0, 0, 1, 1, 0, 5};
    memset(rx, 0, sizeof(rx));
    put32(rx, 1); put32(rx + 4, QCOM_QRTR_DATA);
    put32(rx + 12, 77); put32(rx + 20, sizeof(body));
    put32(rx + 24, 1); put32(rx + 28, MARBLE_DMS_PORT);
    memcpy(rx + 32, body, sizeof(body));
}

int main(void)
{
    marble_modem_dms_reset(&d);
    assert(d.mode == 255 && !d.sent && !d.matched && !d.success);
    qcom_qrtr_init(&q, 1, capture, NULL);
    marble_modem_dms_poll(&d, &q);
    assert(!sent);
    qcom_qrtr_start(&q);
    control(QCOM_QRTR_HELLO, 0, 0, 0, 0);
    control(QCOM_QRTR_NEW_SERVER, 2, 1, 9, 77);
    control(QCOM_QRTR_NEW_SERVER, 2, 0x101, 0, 78);
    control(QCOM_QRTR_NEW_SERVER, 2, 1, 0, 0);
    control(QCOM_QRTR_NEW_SERVER, 2, 1, 0, QCOM_QRTR_PORT_CTRL);
    control(QCOM_QRTR_NEW_SERVER, 3, 1, 0, 50);
    control(QCOM_QRTR_NEW_SERVER, 11, 1, 0, 51);
    marble_modem_dms_poll(&d, &q);
    assert(sent == 1 && !d.sent && !q.local_count);
    assert(marble_modem_service_port(&q, 3) == 50 && marble_modem_service_port(&q, 11) == 51);
    control(QCOM_QRTR_NEW_SERVER, 2, 1, 0, 77);
    refuse = 1;
    marble_modem_dms_poll(&d, &q);
    assert(!d.sent && d.refused == 1 && q.tx_refused == 1);
    refuse = 0;
    for (int i = 0; i < 20; ++i) marble_modem_dms_poll(&d, &q);
    assert(sent == 2 && d.sent && d.txn == 1 && txlen == 40 && !q.local_count);
    const uint8_t want[] = {0, 1, 0, 0x2d, 0, 0, 0, 0};
    assert(marble_dms_le32(tx) == 1 && marble_dms_le32(tx + 4) == QCOM_QRTR_DATA);
    assert(marble_dms_le32(tx + 8) == 1 && marble_dms_le32(tx + 12) == 0x4200);
    assert(marble_dms_le32(tx + 20) == 7 && !marble_dms_le32(tx + 24) &&
           marble_dms_le32(tx + 28) == 77 && !memcmp(tx + 32, want, 8));

    /* Other routes, transactions, indications and message IDs are unrelated. */
    const unsigned wrong[] = {0, 4, 8, 12, 24, 28, 32, 33, 34, 35, 36};
    for (unsigned i = 0; i < sizeof(wrong) / sizeof(wrong[0]); ++i) {
        reply(); rx[wrong[i]] ^= 1;
        marble_modem_dms_observe(&d, &q, rx, 52);
        assert(!d.matched && !d.malformed);
    }
    reply();
    for (unsigned n = 0; n < 50; ++n) {
        marble_modem_dms_observe(&d, &q, rx, n);
        assert(!d.matched);
    }
    const unsigned corrupt[] = {37, 38, 39, 40, 41, 42, 44, 46, 47, 48};
    for (unsigned i = 0; i < sizeof(corrupt) / sizeof(corrupt[0]); ++i) {
        reply(); rx[corrupt[i]] ^= 1;
        uint32_t prior = d.malformed;
        deliver(52);
        assert(!d.matched && d.malformed == prior + 1);
    }
    reply(); memcpy(rx + 50, rx + 46, 4); rx[37] += 4; rx[20] += 4;
    deliver(56); assert(!d.matched);
    reply(); memcpy(rx + 50, rx + 39, 7); rx[37] += 7; rx[20] += 7;
    deliver(60); assert(!d.matched);
    reply(); rx[37]++; rx[20]++; deliver(52); assert(!d.matched);
    reply(); deliver(52);
    assert(d.matched && d.success && d.mode == 5 && !d.error);
    rx[49] = 0; deliver(52); marble_modem_dms_finish(&d);
    assert(d.mode == 5 && !d.timeout && sent == 2);

    start(); reply(); assert(d.txn == 2);
    rx[33] = 1; deliver(52); assert(!d.matched);
    reply(); rx[42] = 1; rx[44] = 52; rx[37] = 7; rx[20] = 14; deliver(48);
    assert(d.matched && !d.success && d.mode == 255 && d.error == 52);
    start(); control(QCOM_QRTR_DEL_SERVER, 2, 1, 0, 77);
    reply(); deliver(52); assert(d.stale && !d.matched);
    start(); control(QCOM_QRTR_BYE, 0, 0, 0, 0);
    assert(d.stale && !d.matched);
    start(); marble_modem_dms_finish(&d); reply(); deliver(52);
    assert(d.timeout && !d.matched && !d.success);
    d.txn = 65535;
    start(); assert(d.txn == 1);
    reply(); rx[49] = 0; deliver(50);
    assert(d.success && d.mode == 0 && !d.error);
    puts("PASS DMS read-only QRTR discovery, request, matching, TLVs, reset and timeout");
    return 0;
}
