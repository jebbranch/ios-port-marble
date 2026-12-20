/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include "MarbleSsc.h"
#include <string.h>

enum { WT_VARINT = 0, WT_FIXED64 = 1, WT_BYTES = 2, WT_FIXED32 = 5 };

typedef struct { uint8_t *p, *end; int bad; } Writer;
static void put8(Writer *w, uint8_t v) { if (w->p >= w->end) { w->bad = 1; return; } *w->p++ = v; }
static void put16(uint8_t *p, uint16_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static uint16_t get16(const uint8_t *p) { return (uint16_t)(p[0] | ((uint16_t)p[1] << 8)); }
static uint32_t get32(const uint8_t *p) { return (uint32_t)get16(p) | ((uint32_t)get16(p + 2) << 16); }
static uint64_t get64(const uint8_t *p) {
    return (uint64_t)get32(p) | ((uint64_t)get32(p + 4) << 32);
}
static void put_varint(Writer *w, uint64_t v) {
    do { uint8_t b = (uint8_t)(v & 0x7f); v >>= 7; put8(w, (uint8_t)(b | (v ? 0x80 : 0))); } while (v && !w->bad);
}
static void put_tag(Writer *w, uint32_t field, uint32_t type) { put_varint(w, ((uint64_t)field << 3) | type); }
static void put_fixed32(Writer *w, uint32_t v) { for (unsigned i = 0; i != 4; ++i) put8(w, (uint8_t)(v >> (8 * i))); }
static void put_fixed64(Writer *w, uint64_t v) { for (unsigned i = 0; i != 8; ++i) put8(w, (uint8_t)(v >> (8 * i))); }
static void put_bytes(Writer *w, const void *p, size_t n) {
    put_varint(w, n);
    if (n > (size_t)(w->end - w->p)) { w->bad = 1; return; }
    memcpy(w->p, p, n); w->p += n;
}

static int encode_client(uint16_t txn, MarbleSscSuid suid, uint32_t msg_id,
                         const uint8_t *inner, size_t inner_len, uint8_t *out, size_t cap) {
    uint8_t suid_buf[24], body[128], pb[256];
    Writer sw = { suid_buf, suid_buf + sizeof suid_buf, 0 };
    Writer bw = { body, body + sizeof body, 0 };
    Writer pw = { pb, pb + sizeof pb, 0 };
    put_tag(&sw, 1, WT_FIXED64); put_fixed64(&sw, suid.low);
    put_tag(&sw, 2, WT_FIXED64); put_fixed64(&sw, suid.high);
    if (sw.bad || (inner_len && !inner)) return -1;
    if (inner_len) { put_tag(&bw, 2, WT_BYTES); put_bytes(&bw, inner, inner_len); }
    put_tag(&pw, 1, WT_BYTES); put_bytes(&pw, suid_buf, (size_t)(sw.p - suid_buf));
    put_tag(&pw, 2, WT_FIXED32); put_fixed32(&pw, msg_id);
    /* APSS + wakeup delivery, sns_suspend_config {1, 0}. */
    static const uint8_t suspend_cfg[] = { 0x08, 0x01, 0x10, 0x00 };
    put_tag(&pw, 3, WT_BYTES); put_bytes(&pw, suspend_cfg, sizeof suspend_cfg);
    put_tag(&pw, 4, WT_BYTES); put_bytes(&pw, body, (size_t)(bw.p - body));
    if (sw.bad || bw.bad || pw.bad) return -1;
    const size_t pb_len = (size_t)(pw.p - pb);
    const size_t body_len = 3 + 2 + pb_len + 4;
    if (!out || cap < 7 + body_len || pb_len > 0xffff) return -1;
    out[0] = 0; put16(out + 1, txn); put16(out + 3, MARBLE_SSC_MSG_CONTROL); put16(out + 5, (uint16_t)body_len);
    size_t at = 7;
    out[at++] = 1; put16(out + at, (uint16_t)(2 + pb_len)); at += 2;
    put16(out + at, (uint16_t)pb_len); at += 2; memcpy(out + at, pb, pb_len); at += pb_len;
    out[at++] = 0x10; put16(out + at, 1); at += 2; out[at++] = 1; /* REPORT_TYPE_LARGE */
    return (int)at;
}

int marble_ssc_encode_lookup_mode(const char *data_type, int only_default, uint16_t txn, uint8_t *out, size_t cap) {
    if (!data_type || !*data_type || strlen(data_type) > 64 || !out) return -1;
    uint8_t inner[96]; Writer w = { inner, inner + sizeof inner, 0 };
    put_tag(&w, 1, WT_BYTES); put_bytes(&w, data_type, strlen(data_type));
    put_tag(&w, 2, WT_VARINT); put_varint(&w, 1); /* notify when sensor registration finishes */
    put_tag(&w, 3, WT_VARINT); put_varint(&w, only_default ? 1 : 0);
    if (w.bad) return -1;
    return encode_client(txn, (MarbleSscSuid){ MARBLE_SSC_SUID_LOOKUP_LOW, MARBLE_SSC_SUID_LOOKUP_HIGH },
                         512, inner, (size_t)(w.p - inner), out, cap);
}

int marble_ssc_encode_suid_lookup(const char *data_type, uint16_t txn, uint8_t *out, size_t cap) {
    return marble_ssc_encode_lookup_mode(data_type, 0, txn, out, cap);
}

int marble_ssc_encode_attr_request(MarbleSscSuid suid, uint16_t txn, uint8_t *out, size_t cap) {
    static const uint8_t inner[] = { 0x10, 0x00 };
    return encode_client(txn, suid, 1, inner, sizeof inner, out, cap);
}

int marble_ssc_encode_enable(MarbleSscSuid suid, int on_change, uint16_t txn, uint8_t *out, size_t cap) {
    if (!suid.low && !suid.high) return -1;
    if (on_change) return encode_client(txn, suid, MARBLE_SSC_MSG_ENABLE_CHANGE, NULL, 0, out, cap);
    // sns_std_sensor_config.sample_rate, fixed32 10 Hz. No kernel FP instructions.
    static const uint8_t rate[] = {0x0d, 0, 0, 0x20, 0x41};
    return encode_client(txn, suid, MARBLE_SSC_MSG_ENABLE_CONT, rate, sizeof rate, out, cap);
}

int marble_ssc_parse_qmi(const uint8_t *packet, size_t length, MarbleSscQmi *out) {
    if (!packet || !out || length < 7) return -1;
    const uint16_t body = get16(packet + 5);
    if (body != length - 7) return -1;
    for (size_t at = 7; at < length;) {
        if (length - at < 3) return -1;
        size_t n = get16(packet + at + 1);
        if (n > length - at - 3) return -1;
        at += 3 + n;
    }
    out->type = packet[0]; out->transaction = get16(packet + 1); out->message = get16(packet + 3);
    out->tlvs = packet + 7; out->length = body; return 0;
}

const uint8_t *marble_ssc_qmi_tlv(const MarbleSscQmi *msg, uint8_t type, uint16_t *length) {
    if (!msg || !length) return NULL;
    size_t at = 0;
    while (at + 3 <= msg->length) {
        const uint16_t n = get16(msg->tlvs + at + 1);
        if (n > msg->length - at - 3) return NULL;
        if (msg->tlvs[at] == type) { *length = n; return msg->tlvs + at + 3; }
        at += 3 + n;
    }
    return NULL;
}

static int varint(const uint8_t **p, const uint8_t *end, uint64_t *v) {
    uint64_t x = 0; unsigned shift = 0;
    while (*p < end && shift < 64) { uint8_t b = *(*p)++; if (shift == 63 && b > 1) return -1; x |= (uint64_t)(b & 0x7f) << shift; if (!(b & 0x80)) { *v = x; return 0; } shift += 7; }
    return -1;
}
static int slice(const uint8_t **p, const uint8_t *end, const uint8_t **s, size_t *n) {
    uint64_t v; if (varint(p, end, &v) || v > (uint64_t)(end - *p)) return -1; *s = *p; *n = (size_t)v; *p += *n; return 0;
}
static int skip(const uint8_t **p, const uint8_t *end, uint32_t wt) {
    uint64_t v; const uint8_t *s; size_t n;
    if (wt == WT_VARINT) return varint(p, end, &v);
    if (wt == WT_FIXED64) { if ((size_t)(end - *p) < 8) return -1; *p += 8; return 0; }
    if (wt == WT_BYTES) return slice(p, end, &s, &n);
    if (wt == WT_FIXED32) { if ((size_t)(end - *p) < 4) return -1; *p += 4; return 0; }
    return -1;
}

static int decode_suid(const uint8_t *buf, size_t len, MarbleSscSuid *out) {
    const uint8_t *p = buf, *end = buf + len; int lo = 0, hi = 0; *out = (MarbleSscSuid){0, 0};
    while (p < end) { uint64_t tag; if (varint(&p, end, &tag)) return -1; uint32_t f = tag >> 3, wt = tag & 7;
        if (f == 1 && wt == WT_FIXED64) { if ((size_t)(end-p)<8) return -1; out->low=get64(p); p+=8; lo=1; }
        else if (f == 2 && wt == WT_FIXED64) { if ((size_t)(end-p)<8) return -1; out->high=get64(p); p+=8; hi=1; }
        else if (skip(&p,end,wt)) return -1;
    }
    return lo && hi ? 0 : -1;
}

int marble_ssc_decode_suid_event(const uint8_t *payload, size_t length, MarbleSscSuidEvent *out) {
    if (!payload || !out) return -1; memset(out, 0, sizeof *out);
    const uint8_t *p=payload, *end=payload+length;
    while (p<end) { uint64_t tag; if (varint(&p,end,&tag)) return -1; uint32_t f=tag>>3, wt=tag&7; const uint8_t *s; size_t n;
        if (f == 1 && wt == WT_BYTES) { if (slice(&p,end,&s,&n)) return -1; /* SUID lookup event data_type is field 1 in the enclosing event. */
            if (n && !s[n-1]) --n;
            if (!n || n >= sizeof(out->data_type) || out->data_type[0]) return -1;
            for (size_t i=0; i<n; ++i) if (!s[i]) return -1;
            size_t copy=n; memcpy(out->data_type,s,copy); out->data_type[copy]=0;
        } else if (f == 2 && wt == WT_BYTES) { if (slice(&p,end,&s,&n) || out->count == 8 || decode_suid(s,n,&out->suids[out->count])) return -1; out->count++; }
        else if (skip(&p,end,wt)) return -1;
    }
    return out->data_type[0] ? 0 : -1;
}

int marble_ssc_f32_bits_to_milli(uint32_t bits, int64_t *out) {
    if (!out) return -1; uint32_t sign=bits>>31, exp=(bits>>23)&0xff, frac=bits&0x7fffff;
    if (exp == 0xff) return -1;
    int32_t e = exp ? (int32_t)exp - 127 : -126; uint64_t mant = exp ? (1u<<23)|frac : frac;
    int64_t num = (int64_t)mant * 1000; int shift = e - 23;
    if (shift >= 0) { if (shift >= 63 || num > (INT64_MAX >> shift)) return -1; num <<= shift; }
    else { shift = -shift; if (shift > 62) num = 0; else num = (num + (INT64_C(1) << (shift-1))) >> shift; }
    *out = sign ? -num : num; return 0;
}

int marble_ssc_decode_std_event(const uint8_t *payload, size_t length, MarbleSscStdEvent *out) {
    if (!payload || !out) return -1; memset(out,0,sizeof *out); const uint8_t *p=payload,*end=payload+length;
    while (p<end) { uint64_t tag; if (varint(&p,end,&tag)) return -1; uint32_t f=tag>>3,wt=tag&7;
        if (f == 1 && wt == WT_BYTES) { const uint8_t *s; size_t n; if (slice(&p,end,&s,&n) || (n&3)) return -1; for(size_t i=0;i<n;i+=4){ if(out->count<8){out->raw_f32[out->count]=get32(s+i); out->valid[out->count]=(uint8_t)(marble_ssc_f32_bits_to_milli(out->raw_f32[out->count],&out->value_milli[out->count])==0); out->count++;} out->total_count++;} }
        else if (f == 1 && wt == WT_FIXED32) { if((size_t)(end-p)<4)return -1; if(out->count<8){out->raw_f32[out->count]=get32(p);out->valid[out->count]=(uint8_t)(marble_ssc_f32_bits_to_milli(out->raw_f32[out->count],&out->value_milli[out->count])==0);out->count++;}out->total_count++;p+=4; }
        else if (f == 2 && wt == WT_VARINT) {uint64_t v;if(varint(&p,end,&v))return -1;out->accuracy=(int32_t)v;out->has_accuracy=1;}
        else if (skip(&p,end,wt)) return -1;
    }
    return out->count || out->has_accuracy ? 0 : -1;
}

int marble_ssc_decode_prox_event(const uint8_t *payload, size_t length, MarbleSscProxEvent *out) {
    if (!payload || !out) return -1; memset(out,0,sizeof *out); const uint8_t *p=payload,*end=payload+length;
    while(p<end){uint64_t tag;if(varint(&p,end,&tag))return -1;uint32_t f=tag>>3,wt=tag&7;if(wt==WT_VARINT&&(f==1||f==2||f==3)){uint64_t v;if(varint(&p,end,&v))return -1;if(f==1){if(v>1 || out->has_near)return -1;out->near=(int32_t)v;out->has_near=1;}else if(f==2)out->distance=(int32_t)v;else out->accuracy=(int32_t)v;}else if(skip(&p,end,wt))return -1;}
    return out->has_near ? 0 : -1;
}

/* SNS_CLIENT_REPORT_IND carries one source SUID and repeated event bodies.
 * Inner id 768 is a lookup response only when sent by the lookup SUID. */
static int read_event(const uint8_t *p, size_t n, MarbleSscSuid source,
                      MarbleSscEventFn callback, void *ctx)
{
    const uint8_t *end = p + n, *payload = NULL;
    size_t bytes = 0;
    uint32_t id = 0;
    uint64_t ticks = 0;
    unsigned seen = 0;
    while (p < end) {
        uint64_t tag;
        if (varint(&p, end, &tag) || tag < 8 || tag > UINT32_MAX) return -1;
        if (tag == 13) {
            if ((seen & 1) || end - p < 4) return -1;
            id = get32(p); p += 4; seen |= 1;
        } else if (tag == 17) {
            if ((seen & 2) || end - p < 8) return -1;
            ticks = get64(p); p += 8; seen |= 2;
        } else if (tag == 26) {
            if ((seen & 4) || slice(&p, end, &payload, &bytes)) return -1;
            seen |= 4;
        } else if (skip(&p, end, tag & 7)) return -1;
    }
    if (!(seen & 1)) return -1;
    if (callback) callback(ctx, source, id, ticks, payload, bytes);
    return 0;
}

int marble_ssc_decode_report(const MarbleSscQmi *msg, MarbleSscEventFn callback, void *ctx)
{
    if (!msg || msg->type != 4 || (msg->message != MARBLE_SSC_MSG_REPORT_SMALL &&
                                  msg->message != MARBLE_SSC_MSG_REPORT_LARGE)) return -1;
    uint16_t size = 0;
    const uint8_t *buf = marble_ssc_qmi_tlv(msg, 2, &size);
    if (!buf || size < 2 || get16(buf) != size - 2) return -1;
    const uint8_t *end = buf + size;
    MarbleSscSuid source = {0, 0};
    unsigned count = 0;
    for (unsigned pass = 0; pass < 2; ++pass) {
        const uint8_t *p = buf + 2;
        unsigned have_source = 0;
        count = 0;
        while (p < end) {
            uint64_t tag;
            if (varint(&p, end, &tag) || tag < 8 || tag > UINT32_MAX) return -1;
            if (tag == 10 || tag == 18) {
                const uint8_t *s;
                size_t n;
                if (slice(&p, end, &s, &n)) return -1;
                if (tag == 10) {
                    if (have_source++ || decode_suid(s, n, &source)) return -1;
                } else if (++count > 64 || read_event(s, n, source, pass ? callback : NULL, ctx)) return -1;
            } else if (skip(&p, end, tag & 7)) return -1;
        }
        if (!have_source || !count) return -1;
    }
    return (int)count;
}

/* Extract optional advertised capabilities. Rates are not measured samples. */
static int attribute_values(const uint8_t *p, size_t len, uint64_t id, uint32_t *rate, uint32_t *stream)
{
    const uint8_t *end = p + len;
    while (p < end) {
        uint64_t tag;
        const uint8_t *v;
        size_t n;
        if (varint(&p,end,&tag) || tag < 8) return -1;
        if (tag != 10) { if (skip(&p,end,tag&7)) return -1; continue; }
        if (slice(&p,end,&v,&n)) return -1;
        const uint8_t *stop = v + n;
        while (v < stop) {
            if (varint(&v,stop,&tag) || tag < 8) return -1;
            const uint8_t *value = v;
            if (skip(&v,stop,tag&7)) return -1;
            if (id == 6 && tag == 29) {
                int64_t mhz;
                if (!marble_ssc_f32_bits_to_milli(get32(value),&mhz) && mhz > 0 &&
                    mhz <= UINT32_MAX && (!*rate || mhz < *rate)) *rate = (uint32_t)mhz;
            } else if (id == 16 && tag == 33 && get64(value) <= 1)
                *stream = (uint32_t)get64(value) + 1;
        }
    }
    return 0;
}

int marble_ssc_capabilities(const uint8_t *p, size_t len, uint32_t *rate, uint32_t *stream)
{
    const uint8_t *end = p + len;
    uint32_t r = 0, s = 0;
    while (p < end) {
        uint64_t tag, id = UINT64_MAX;
        const uint8_t *a, *values = NULL;
        size_t n, bytes = 0;
        if (varint(&p,end,&tag) || tag < 8) return -1;
        if (tag != 10) { if (skip(&p,end,tag&7)) return -1; continue; }
        if (slice(&p,end,&a,&n)) return -1;
        const uint8_t *stop = a + n;
        while (a < stop) {
            if (varint(&a,stop,&tag) || tag < 8) return -1;
            if (tag == 8) { if (varint(&a,stop,&id)) return -1; }
            else if (tag == 18) { if (slice(&a,stop,&values,&bytes)) return -1; }
            else if (skip(&a,stop,tag&7)) return -1;
        }
        if (values && (id == 6 || id == 16) && attribute_values(values,bytes,id,&r,&s)) return -1;
    }
    if (!r && !s) return -1;
    if (r) *rate = r;
    if (s) *stream = s;
    return 0;
}
