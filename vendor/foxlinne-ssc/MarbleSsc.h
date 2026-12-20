/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Qualcomm SSC wire helpers for the marble SM7475 sensor probe.
 * This file deliberately contains no MMIO, no polling and no device assumptions. */
#ifndef MARBLE_SSC_H
#define MARBLE_SSC_H

#include <stddef.h>
#include <stdint.h>

#define MARBLE_SSC_SERVICE 400u
#define MARBLE_SSC_MSG_CONTROL 0x0020u
#define MARBLE_SSC_MSG_REPORT_SMALL 0x0021u
#define MARBLE_SSC_MSG_REPORT_LARGE 0x0022u
#define MARBLE_SSC_MSG_SUID_REQ 512u
#define MARBLE_SSC_MSG_ATTR_REQ 1u
#define MARBLE_SSC_MSG_ENABLE_CONT 513u
#define MARBLE_SSC_MSG_ENABLE_CHANGE 514u
#define MARBLE_SSC_MSG_PROX_RECURRENT 1031u
#define MARBLE_SSC_MSG_SUID_EVENT 768u
#define MARBLE_SSC_MSG_ATTR_EVENT 128u
#define MARBLE_SSC_MSG_STD_EVENT 1025u
#define MARBLE_SSC_MSG_PROX_EVENT 769u

#define MARBLE_SSC_SUID_LOOKUP_LOW UINT64_C(0xABABABABABABABAB)
#define MARBLE_SSC_SUID_LOOKUP_HIGH UINT64_C(0xABABABABABABABAB)

typedef struct {
    uint64_t low;
    uint64_t high;
} MarbleSscSuid;

typedef struct {
    uint8_t type;
    uint16_t transaction;
    uint16_t message;
    const uint8_t *tlvs;
    uint16_t length;
} MarbleSscQmi;

typedef struct {
    char data_type[32];
    uint32_t count;
    MarbleSscSuid suids[8];
} MarbleSscSuidEvent;

typedef struct {
    uint32_t count;
    uint32_t total_count;
    uint32_t raw_f32[8];
    int64_t value_milli[8];
    uint8_t valid[8];
    uint8_t has_accuracy;
    int32_t accuracy;
} MarbleSscStdEvent;

typedef struct {
    uint8_t has_near;
    int32_t near;
    int32_t distance;
    int32_t accuracy;
} MarbleSscProxEvent;

typedef void (*MarbleSscEventFn)(void *, MarbleSscSuid, uint32_t, uint64_t, const uint8_t *, size_t);
/* Decode the full sns_client_event_msg, validating all events before callbacks. */
int marble_ssc_capabilities(const uint8_t *, size_t, uint32_t *, uint32_t *);
int marble_ssc_decode_report(const MarbleSscQmi *, MarbleSscEventFn, void *);
int marble_ssc_encode_lookup_mode(const char *, int, uint16_t, uint8_t *, size_t);
int marble_ssc_encode_suid_lookup(const char *data_type, uint16_t txn, uint8_t *out, size_t cap);
int marble_ssc_encode_enable(MarbleSscSuid suid, int on_change, uint16_t txn, uint8_t *out, size_t cap);
int marble_ssc_encode_attr_request(MarbleSscSuid suid, uint16_t txn, uint8_t *out, size_t cap);
int marble_ssc_parse_qmi(const uint8_t *packet, size_t length, MarbleSscQmi *out);
const uint8_t *marble_ssc_qmi_tlv(const MarbleSscQmi *msg, uint8_t type, uint16_t *length);
int marble_ssc_decode_suid_event(const uint8_t *payload, size_t length, MarbleSscSuidEvent *out);
int marble_ssc_decode_std_event(const uint8_t *payload, size_t length, MarbleSscStdEvent *out);
int marble_ssc_decode_prox_event(const uint8_t *payload, size_t length, MarbleSscProxEvent *out);
int marble_ssc_f32_bits_to_milli(uint32_t bits, int64_t *out);

#endif
