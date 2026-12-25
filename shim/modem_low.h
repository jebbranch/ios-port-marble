/* Optional handoff of a relocated, AP-owned portion of the embedded Image.
 * Include after struct payload. All ranges below are half-open. No SCM calls,
 * no access to the modem, and no assignment of memory to a remote processor.
 */
#pragma once

#define ML_BEGIN       0xa8000000ULL
#define ML_LIMIT       0xb6000000ULL
#define ML_SIZE        0x290000ULL   /* 64 KiB metadata slot + 2.5 MiB staging */
#define ML_RECORD      0x2000ULL
#define ML_MAGIC       0x31444e4843504d53ULL
#define ML_HIGH        0x840000000ULL
#define ML_HIGH_SIZE   0x100000000ULL

struct ml_handoff {
	uint64_t magic, low, end, image, image_end, segment, segment_end, high_segment;
};
_Static_assert(sizeof(struct ml_handoff) == 64, "MPSS low-memory handoff layout");

static int ml_space(char c)
{
	return c == ' ' || c == '\t' || c == '\r' || c == '\n';
}

/* Only one exact, zero-valued placeholder permits a handoff. Neutralize
 * untrusted pre-filled values, including duplicates, before parsing the DT. */
static int ml_slot(volatile char *line)
{
	static const char key[] = "marblemodemlow=";
	const unsigned k = sizeof(key) - 1;
	unsigned count = 0, i = 0;
	int slot = -1;
	while (i < BOOT_LINE_LENGTH && line[i]) {
		if (ml_space(line[i])) { ++i; continue; }
		unsigned start = i;
		while (i < BOOT_LINE_LENGTH && line[i] && !ml_space(line[i])) ++i;
		if (i - start < k) continue;
		unsigned j = 0;
		while (j < k && line[start + j] == key[j]) ++j;
		if (j != k) continue;
		++count;
		unsigned val = start + k;
		int ok = i - val == 10 && line[val] == '0' && line[val + 1] == 'x';
		for (j = val + 2; ok && j < i; ++j) ok = line[j] == '0';
		if (ok) slot = (int)(val + 2);
		else for (j = val; j < i; ++j) line[j] = '0';
	}
	return (i < BOOT_LINE_LENGTH && count == 1) ? slot : -1;
}

static uint32_t ml_be32(const volatile uint8_t *p)
{
	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
	       ((uint32_t)p[2] << 8) | p[3];
}

static uint64_t ml_be64(const volatile uint8_t *p)
{
	return ((uint64_t)ml_be32(p) << 32) | ml_be32(p + 4);
}

static int ml_name(const volatile uint8_t *p, uint32_t room, const char *name, int unit)
{
	unsigned i = 0;
	while (i < room && name[i] && p[i] == (uint8_t)name[i]) ++i;
	return i < room && !name[i] && (!p[i] || (unit && p[i] == '@'));
}

/* Check the actual ABL DT, including the reserve map, direct reserved-memory
 * children, platform DRAM and the initrd. The marble FDT uses two address
 * and two size cells. Unsupported or incomplete layouts leave the slot zero. */
static int ml_dt_ok(const volatile uint8_t *f, uint64_t pa, uint64_t low)
{
	if (!f || (pa & 3) || pa < 0x80000000 || pa > 0x100000000ULL - 40 ||
	    ml_be32(f) != 0xd00dfeed) return 0;
	uint32_t total = ml_be32(f + 4), cur = ml_be32(f + 8);
	uint32_t names = ml_be32(f + 12), reserve = ml_be32(f + 16);
	uint32_t ns = ml_be32(f + 32), len = ml_be32(f + 36);
	uint64_t end = low + ML_SIZE;
	if (total < 40 || total > 0x1000000 || pa + total > 0x100000000ULL ||
	    (pa < end && low < pa + total) || ml_be32(f + 20) < 17 ||
	    cur < 40 || (cur & 3) || cur > total || len > total - cur ||
	    names < 40 || names > total || ns > total - names ||
	    reserve < 40 || (reserve & 7) || reserve > cur) return 0;
	for (;;) {
		if (cur - reserve < 16) return 0;
		uint64_t base = ml_be64(f + reserve), n = ml_be64(f + reserve + 8);
		if (!base && !n) break;
		if (n > UINT64_MAX - base || (base < end && low < base + n)) return 0;
		reserve += 16;
	}
	enum { OTHER, CHOSEN, MEMORY, RESERVED } group = OTHER;
	uint32_t stop = cur + len, depth = 0, cells = 0, init = 0;
	uint64_t rd_lo = 0, rd_hi = 0;
	int ram = 0, root = 0;
	while (stop - cur >= 4) {
		uint32_t tag = ml_be32(f + cur);
		cur += 4;
		if (tag == 1) {
			if (!depth && root++) return 0;
			if (++depth == 2) {
				if (ml_name(f + cur, stop - cur, "chosen", 0)) group = CHOSEN;
				else if (ml_name(f + cur, stop - cur, "memory", 1)) group = MEMORY;
				else if (ml_name(f + cur, stop - cur, "reserved-memory", 0)) group = RESERVED;
				else group = OTHER;
			}
			while (cur < stop && f[cur]) ++cur;
			if (cur >= stop) return 0;
			cur = (cur + 4u) & ~3u;
		} else if (tag == 2) {
			if (!depth) return 0;
			if (depth-- == 2) group = OTHER;
		} else if (tag == 3) {
			if (stop - cur < 8 || !depth) return 0;
			uint32_t n = ml_be32(f + cur), off = ml_be32(f + cur + 4);
			cur += 8;
			if (n > stop - cur || off >= ns) return 0;
			const volatile uint8_t *key = f + names + off, *value = f + cur;
			if (depth == 1 || (depth == 2 && group == RESERVED)) {
				uint32_t bit = ml_name(key, ns - off, "#address-cells", 0) ? 1u :
				    ml_name(key, ns - off, "#size-cells", 0) ? 2u : 0;
				if (bit && (n != 4 || ml_be32(value) != 2)) return 0;
				cells |= depth == 1 ? bit : bit << 2;
			}
			if (depth == 2 && group == CHOSEN) {
				uint32_t bit = ml_name(key, ns - off, "linux,initrd-start", 0) ? 1u :
				    ml_name(key, ns - off, "linux,initrd-end", 0) ? 2u : 0;
				if (bit) {
					if ((init & bit) || (n != 4 && n != 8)) return 0;
					init |= bit;
					uint64_t addr = n == 4 ? ml_be32(value) : ml_be64(value);
					if (bit == 1) rd_lo = addr;
					else rd_hi = addr;
				}
			}
			if (((depth == 2 && group == MEMORY) || (depth == 3 && group == RESERVED)) &&
			    ml_name(key, ns - off, "reg", 0)) {
				if (!n || (n & 15)) return 0;
				for (uint32_t j = 0; j < n; j += 16) {
					uint64_t a = ml_be64(value + j), b = ml_be64(value + j + 8);
					if (b > UINT64_MAX - a) return 0;
					if (group == MEMORY && a <= low && end <= a + b) ram = 1;
					if (group == RESERVED && a < end && low < a + b) return 0;
				}
			}
			cur += (n + 3u) & ~3u;
		} else if (tag == 9) {
			return !depth && cells == 15 && ram && init == 3 &&
			    rd_lo && rd_lo < rd_hi && (rd_hi <= low || end <= rd_lo);
		} else if (tag != 4) return 0;
		if (cur > stop) return 0;
	}
	return 0;
}

/* The Image size includes the payload. Verify its exact file layout before
 * choosing a single copied segment. Never use vmsize padding or the ADT. */
static int ml_select(uint64_t head, uint64_t emb, uint64_t image_size,
    const struct payload *p, struct ml_handoff *h)
{
	if ((head & 0xfff) || (emb & 0xfff) || head < ML_BEGIN || head >= ML_LIMIT ||
	    image_size > ML_LIMIT - head || emb <= head || emb >= head + image_size ||
	    head + image_size > FB_BASE || p->phys_base != ML_HIGH ||
	    p->mem_size != ML_HIGH_SIZE || !p->nsegs || p->nsegs > 64) return 0;
	uint64_t size = head + image_size - emb;
	uint64_t offset = sizeof(*p) + p->nsegs * sizeof(struct payload_seg);
	if (offset > size || p->adt_off > size || p->adt_off < offset ||
	    !p->adt_size || p->adt_size > size - p->adt_off ||
	    ((p->adt_off + p->adt_size + 15) & ~15ULL) != size) return 0;
	int selected = 0;
	for (uint32_t i = 0; i < p->nsegs; ++i) {
		const struct payload_seg *s = &p->segs[i];
		if (s->vmaddr < p->virt_base || s->vmaddr - p->virt_base >= ML_HIGH_SIZE ||
		    s->vmsize > ML_HIGH_SIZE - (s->vmaddr - p->virt_base) ||
		    s->file_size > s->vmsize || s->file_off != offset || offset > p->adt_off ||
		    s->file_size > p->adt_off - offset) return 0;
		uint64_t begin = emb + offset, end = begin + s->file_size;
		uint64_t low = (begin + 0xffff) & ~0xffffULL;
		offset = (offset + s->file_size + 15) & ~15ULL;
		if (selected || low + ML_SIZE > end) continue;
		h->magic = ML_MAGIC;
		h->low = low;
		h->end = low + ML_SIZE;
		h->image = head;
		h->image_end = head + image_size;
		h->segment = begin;
		h->segment_end = end;
		h->high_segment = ML_HIGH + (s->vmaddr - p->virt_base);
		selected = 1;
	}
	return selected && offset == p->adt_off;
}

/* Match every word of the reclaimed source to its high copy. Wipe the
 * source before putting the handoff after the private 8 KiB metadata slot. */
static int ml_publish(volatile char *line, int slot, const struct ml_handoff *h,
    volatile uint64_t *src, const volatile uint64_t *dst)
{
	static const char hex[] = "0123456789abcdef";
	for (uint32_t i = 0; i < ML_SIZE / 8; ++i)
		if (src[i] != dst[i]) return 0;
	for (uint32_t i = 0; i < ML_SIZE / 8; ++i) src[i] = 0;
	volatile struct ml_handoff *r = (volatile struct ml_handoff *)(src + ML_RECORD / 8);
	r->low = h->low; r->end = h->end;
	r->image = h->image; r->image_end = h->image_end;
	r->segment = h->segment; r->segment_end = h->segment_end;
	r->high_segment = h->high_segment;
	r->magic = h->magic;
	for (unsigned i = 0; i < 8; ++i) line[slot + i] = hex[(h->low >> (28 - i * 4)) & 15];
	return 1;
}
