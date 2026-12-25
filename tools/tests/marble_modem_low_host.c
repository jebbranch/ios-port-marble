/* Host-only synthetic tests. No firmware, device, or private payload needed. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <assert.h>
/* Load exactly the same payload definition as the freestanding binary. */
#include "modem_low_test_layout.h"
#include "modem_low.h"

static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr, "FAIL line %d: %s\n", __LINE__, #x); exit(1); } } while (0)
static uint8_t dt[4096];
static unsigned cur, ns, mem_reg, rsv_reg, rd_start, rd_end;
static void wr32(unsigned i, uint32_t n)
{
	dt[i] = n >> 24; dt[i + 1] = n >> 16; dt[i + 2] = n >> 8; dt[i + 3] = n;
}
static void wr64(unsigned i, uint64_t n) { wr32(i, (uint32_t)(n >> 32)); wr32(i + 4, (uint32_t)n); }
static void add(uint32_t n) { wr32(cur, n); cur += 4; }
static void begin(const char *name)
{
	add(1);
	memcpy(dt + cur, name, strlen(name) + 1);
	cur = (cur + (unsigned)strlen(name) + 4) & ~3u;
}
static unsigned prop(const char *name, unsigned size)
{
	add(3); add(size); add(ns);
	memcpy(dt + 2048 + ns, name, strlen(name) + 1);
	ns += (unsigned)strlen(name) + 1;
	cur += size;
	return cur - size;
}
static void cells(void)
{
	wr32(prop("#address-cells", 4), 2);
	wr32(prop("#size-cells", 4), 2);
}
static void make_dt(void)
{
	memset(dt, 0, sizeof(dt)); ns = 0; cur = 72;
	begin(""); cells();
	begin("chosen");
	rd_start = prop("linux,initrd-start", 8); wr64(rd_start, 0xb67b6000);
	rd_end = prop("linux,initrd-end", 8); wr64(rd_end, 0xb7ffe9c0); add(2);
	begin("memory@80000000"); mem_reg = prop("reg", 32);
	wr64(mem_reg, 0x80000000); wr64(mem_reg + 8, 0x6a000000);
	wr64(mem_reg + 16, ML_HIGH); wr64(mem_reg + 24, ML_HIGH_SIZE); add(2);
	begin("reserved-memory"); cells();
	begin("ramoops@0xa7000000"); rsv_reg = prop("reg", 16);
	wr64(rsv_reg, 0xa7000000); wr64(rsv_reg + 8, 0x400000);
	add(2); add(2); add(2); add(9);
	wr32(0, 0xd00dfeed); wr32(4, 2048 + ns); wr32(8, 72); wr32(12, 2048);
	wr32(16, 40); wr32(20, 17); wr32(24, 16); wr32(32, ns); wr32(36, cur - 72);
}
static void check_dt(uint64_t low)
{
	const uint64_t pa = 0xb6000000;
	make_dt();
	CHECK(ml_dt_ok(dt, pa, low)); CHECK(!ml_dt_ok(NULL, pa, low));
	CHECK(!ml_dt_ok(dt, low - 4, low)); CHECK(!ml_dt_ok(dt, low + ML_SIZE - 4, low));
	CHECK(!ml_dt_ok(dt, pa + 1, low)); CHECK(!ml_dt_ok(dt, 0x100000000ULL, low));
	wr64(40, low - 8); wr64(48, 16); CHECK(!ml_dt_ok(dt, pa, low));
	wr64(40, low + ML_SIZE); CHECK(ml_dt_ok(dt, pa, low));
	wr64(40, UINT64_MAX - 4); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr64(rsv_reg, low + ML_SIZE - 8); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr64(rd_start, low - 8); CHECK(!ml_dt_ok(dt, pa, low));
	wr64(rd_end, low); CHECK(ml_dt_ok(dt, pa, low));
	wr64(rd_end, low - 8); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr64(mem_reg + 8, low - 0x80000000 + ML_SIZE - 1); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr32(12, UINT32_MAX); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr32(36, UINT32_MAX); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr32(36, cur - 72 - 1); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr32(16, 72); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr32(rsv_reg - 8, 8); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr32(rsv_reg - 4, ns); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr32(20, 16); CHECK(!ml_dt_ok(dt, pa, low));
	make_dt(); wr32(0, 0); CHECK(!ml_dt_ok(dt, pa, low));
}
static void check_cmdline(void)
{
	char abc[BOOT_LINE_LENGTH] = "marbletime=12\tmarblemodemlow=0x00000000 foo";
	CHECK(ml_slot(abc) == (strstr(abc, "0x") - abc + 2));
	char no[BOOT_LINE_LENGTH] = "marbletime=12 xmarblemodemlow=0x00000000";
	CHECK(ml_slot(no) == -1 && !strcmp(no, "marbletime=12 xmarblemodemlow=0x00000000"));
	char dup[BOOT_LINE_LENGTH] = "marblemodemlow=0x00000000 marblemodemlow=0x00000000";
	CHECK(ml_slot(dup) == -1);
	char bad[BOOT_LINE_LENGTH] = "marblemodemlow=0xa8b10000";
	CHECK(ml_slot(bad) == -1 && !strcmp(bad, "marblemodemlow=0000000000"));
	memset(bad, 'a', sizeof(bad)); CHECK(ml_slot(bad) == -1);
	strcpy(bad, "marblemodemlow=0x0000000"); CHECK(ml_slot(bad) == -1);
	strcpy(bad, "marblemodemlow=0x000000000"); CHECK(ml_slot(bad) == -1);
}
int main(void)
{
	check_cmdline();
	uint64_t head = ML_BEGIN, emb = head + 0xb19000;
	struct payload *p = calloc(1, sizeof(*p) + 2 * sizeof(struct payload_seg));
	CHECK(p != NULL); p->phys_base = ML_HIGH; p->mem_size = ML_HIGH_SIZE;
	p->nsegs = 2; p->virt_base = 0xfffffe0006000000ULL;
	p->segs[0] = (struct payload_seg){p->virt_base, 0x8000, sizeof(*p) + 64, 0x1234};
	uint64_t off = (p->segs[0].file_off + p->segs[0].file_size + 15) & ~15ULL;
	p->segs[1] = (struct payload_seg){p->virt_base + 0x8000, 0x400000, off, 0x300000};
	p->adt_off = off + 0x300000; p->adt_size = 0xf0;
	uint64_t n = emb - head + p->adt_off + p->adt_size;
	struct ml_handoff h;
	CHECK(ml_select(head, emb, n, p, &h));
	CHECK(h.low == 0xa8b20000 && h.end == 0xa8db0000);
	CHECK(h.segment == emb + off && h.segment_end == h.segment + 0x300000);
	CHECK(h.high_segment == ML_HIGH + 0x8000 && h.image == head && h.image_end == head + n);
	CHECK(!ml_select(head - 0x1000, emb, n, p, &h));
	CHECK(!ml_select(head, emb + 1, n, p, &h));
	CHECK(!ml_select(head, emb, n - 1, p, &h));
	CHECK(!ml_select(head, emb, UINT64_MAX, p, &h));
	CHECK(!ml_select(head, emb, ML_LIMIT - head + 1, p, &h));
	p->segs[1].file_off++; CHECK(!ml_select(head, emb, n, p, &h)); p->segs[1].file_off--;
	p->segs[1].file_size = ML_SIZE; CHECK(!ml_select(head, emb, n, p, &h));
	p->segs[1].file_size = UINT64_MAX; CHECK(!ml_select(head, emb, n, p, &h));
	p->segs[1].file_size = 0x300000;
	p->segs[1].vmaddr = p->virt_base - 1; CHECK(!ml_select(head, emb, n, p, &h));
	p->segs[1].vmaddr = p->virt_base + ML_HIGH_SIZE - 0x1000; CHECK(!ml_select(head, emb, n, p, &h));
	p->segs[1].vmaddr = p->virt_base + 0x8000;
	p->nsegs = 65; CHECK(!ml_select(head, emb, n, p, &h)); p->nsegs = 2;
	p->phys_base = ML_BEGIN; CHECK(!ml_select(head, emb, n, p, &h)); p->phys_base = ML_HIGH;
	CHECK(ml_select(head, emb, n, p, &h));
	check_dt(h.low);
	char line[BOOT_LINE_LENGTH] = "keep=1 marblemodemlow=0x00000000 marbletime=1";
	int slot = ml_slot(line); CHECK(slot >= 0);
	uint64_t *src = malloc(ML_SIZE + 16), *dst = malloc(ML_SIZE);
	CHECK(src != NULL && dst != NULL);
	memset(src, 0xa5, ML_SIZE + 16); memset(dst, 0xa5, ML_SIZE);
	dst[ML_SIZE / 8 - 1] = 0; CHECK(!ml_publish(line, slot, &h, src + 1, dst));
	CHECK(src[1] == src[0] && strstr(line, "0x00000000"));
	dst[ML_SIZE / 8 - 1] = src[0]; CHECK(ml_publish(line, slot, &h, src + 1, dst));
	CHECK(!strcmp(line, "keep=1 marblemodemlow=0xa8b20000 marbletime=1"));
	CHECK(!memcmp(src + 1 + ML_RECORD / 8, &h, 64));
	CHECK(src[0] == 0xa5a5a5a5a5a5a5a5ULL && src[ML_SIZE / 8 + 1] == src[0]);
	unsigned bad = 0;
	for (unsigned i = 0; i < ML_SIZE / 8; ++i) {
		if ((i < ML_RECORD / 8 || i >= (ML_RECORD + 64) / 8) && src[1 + i]) ++bad;
		if (dst[i] != src[0]) ++bad;
	}
	CHECK(!bad);
	free(dst); free(src); free(p);
	printf("PASS %u synthetic handoff checks\n", checks);
	return 0;
}
