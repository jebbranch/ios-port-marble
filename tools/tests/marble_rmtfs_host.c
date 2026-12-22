/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "QcomRmtfs.h"
#include "QcomQrtr.h"

static unsigned checks;
#define CHECK(x) do { if (!(x)) { fprintf(stderr, "%s:%d: %s\n", __FILE__, __LINE__, #x); return 1; } ++checks; } while (0)
static void put16(unsigned char *p, unsigned v) { p[0] = (unsigned char)v; p[1] = (unsigned char)(v >> 8); }
static void put32(unsigned char *p, unsigned v) { put16(p, v); put16(p + 2, v >> 16); }
static unsigned get16(const unsigned char *p) { return p[0] | ((unsigned)p[1] << 8); }
static unsigned get32(const unsigned char *p) { return get16(p) | (get16(p + 2) << 16); }
static unsigned qmi(unsigned char *out, unsigned txn, unsigned msg, const unsigned char *tlv, unsigned n)
{
    out[0] = 0; put16(out + 1, txn); put16(out + 3, msg); put16(out + 5, n); memcpy(out + 7, tlv, n); return 7 + n;
}
static unsigned tlv(unsigned char *out, unsigned type, const void *data, unsigned n)
{
    out[0] = (unsigned char)type; put16(out + 1, n); memcpy(out + 3, data, n); return 3 + n;
}
static unsigned result(const unsigned char *p) { return get16(p + 10); }
static unsigned error(const unsigned char *p) { return get16(p + 12); }

int main(void)
{
    unsigned char part_data[1024], window[2048], req[256], resp[256], body[220];
    memset(part_data, 0x5a, sizeof part_data); memset(window, 0, sizeof window);
    const QcomRmtfsPart parts[] = {{"/boot/modemst1", part_data, sizeof part_data}};
    const QcomRmtfsStore store = {0x10000000ULL, window, sizeof window, parts, 1};

    unsigned n = tlv(body, 1, "/boot/modemst1", 14);
    n = qmi(req, 7, QCOM_RMTFS_OPEN, body, n);
    unsigned rn = qcom_rmtfs_handle(&store, req, n, resp, sizeof resp);
    CHECK(rn == 21 && resp[0] == QCOM_QMI_RESPONSE && get16(resp + 3) == QCOM_RMTFS_OPEN && result(resp) == 0 && get32(resp + 17) == 1);

    n = qmi(req, 8, QCOM_RMTFS_ALLOC_BUFF, NULL, 0);
    rn = qcom_rmtfs_handle(&store, req, n, resp, sizeof resp);
    CHECK(rn == 25 && result(resp) == 0 && get32(resp + 17) == 0x10000000u && get32(resp + 21) == 0);

    unsigned char cid[4], dir = 0, vec[13]; put32(cid, 1); vec[0] = 1; put32(vec + 1, 0); put32(vec + 5, 512); put32(vec + 9, 1);
    n = 0; n += tlv(body + n, 1, cid, 4); n += tlv(body + n, 2, &dir, 1); n += tlv(body + n, 3, vec, sizeof vec);
    const unsigned iovec_body = n;
    n = qmi(req, 9, QCOM_RMTFS_RW_IOVEC, body, iovec_body); rn = qcom_rmtfs_handle(&store, req, n, resp, sizeof resp);
    CHECK(rn == 14 && result(resp) == 0 && !memcmp(window + 512, part_data, 512));
    dir = 1; body[10] = dir; memset(part_data, 0, 512); n = qmi(req, 10, QCOM_RMTFS_RW_IOVEC, body, iovec_body); rn = qcom_rmtfs_handle(&store, req, n, resp, sizeof resp);
    CHECK(rn == 14 && result(resp) == 0 && part_data[0] == 0x5a && part_data[511] == 0x5a);

    put32(vec + 9, 3); n = 0; n += tlv(body + n, 1, cid, 4); n += tlv(body + n, 2, &dir, 1); n += tlv(body + n, 3, vec, sizeof vec);
    n = qmi(req, 11, QCOM_RMTFS_RW_IOVEC, body, n); rn = qcom_rmtfs_handle(&store, req, n, resp, sizeof resp);
    CHECK(rn == 14 && result(resp) == 1 && error(resp) == QCOM_RMTFS_INVALID_ARG);

    n = qmi(req, 12, 0x77, NULL, 0); rn = qcom_rmtfs_handle(&store, req, n, resp, sizeof resp);
    CHECK(rn == 14 && result(resp) == 1 && error(resp) == QCOM_RMTFS_NOT_SUPPORTED);
    CHECK(qcom_rmtfs_handle(&store, req, n, resp, 13) == 0);
    printf("PASS strict RMTFS codec: %u checks\n", checks);
    return 0;
}
