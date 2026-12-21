/* Synthetic-only correctness tests. No vendor firmware or device access. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "marble_mdt.h"

enum { FILE_BYTES = 0x240 };
struct blob {
	const uint8_t *p;
	size_t n;
	unsigned calls;
	int fail;
};
struct pieces {
	struct blob part[3];
	unsigned seen;
	int fail;
};

static int
read_blob(void *context, uint64_t at, void *out, size_t n)
{
	struct blob *b = context;
	b->calls++;
	if (b->fail || at > b->n || n > b->n - at) {
		return 1;
	}
	memcpy(out, b->p + at, n);
	return 0;
}

static int
read_piece(void *context, unsigned piece, uint64_t at, void *out, size_t n)
{
	struct pieces *p = context;
	if (piece >= 3 || p->fail == (int)piece) {
		return 1;
	}
	p->seen |= 1u << piece;
	return read_blob(&p->part[piece], at, out, n);
}

static void
put(uint8_t *bytes, size_t at, uint64_t value, unsigned width)
{
	for (unsigned i = 0; i < width; i++) {
		bytes[at + i] = (uint8_t)(value >> (i * 8));
	}
}

static void
witness(const char *line, int size)
{
	assert(size > 0 && size < 240);
	assert((size_t)size == strlen(line));
	assert(strstr(line, "codec=2 hardware=0\n"));
}

static void
test_valid(uint8_t *bytes, size_t length)
{
	struct blob blob = { bytes, length, 0, 0 };
	marble_mdt_image_t image;
	assert(marble_mdt_parse(&image, length, read_blob, &blob) == 0);
	assert(image.count == 3 && image.hash == 2 && image.relocatable);
	assert(marble_mdt_span(&image) == 0x1000);
	const size_t header = (size_t)image.header_size;
	const size_t meta_size = header + 0x20;
	assert(marble_mdt_metadata_size(&image) == meta_size);
	uint8_t meta[512];
	memset(meta, 0x5a, sizeof(meta));
	assert(marble_mdt_metadata(&image, read_blob, &blob, meta, meta_size - 1)
	    == MARBLE_MDT_TOO_SMALL);
	assert(meta[0] == 0x5a);
	assert(marble_mdt_metadata(&image, read_blob, &blob, meta, sizeof(meta)) == 0);
	assert(!memcmp(meta, bytes, header));
	assert(!memcmp(meta + header, bytes + 0x220, 0x20));
	assert(meta[meta_size] == 0x5a);

	uint8_t packed[512];
	memcpy(packed, bytes, header);
	memcpy(packed + header, bytes + 0x220, 0x20);
	struct blob mdt = { packed, meta_size, 0, 0 };
	marble_mdt_image_t packed_image;
	assert(marble_mdt_parse(&packed_image, mdt.n, read_blob, &mdt) == 0);
	memset(meta, 0, sizeof(meta));
	assert(marble_mdt_metadata(&packed_image, read_blob, &mdt, meta, sizeof(meta)) == 0);
	assert(!memcmp(meta, packed, meta_size));

	uint64_t at = UINT64_MAX;
	assert(marble_mdt_place(&image, 1, 0x90000000, 0x4000, &at) == 0 && at == 0);
	assert(marble_mdt_place(&image, 1, 0x90000000, 0x10, &at) == MARBLE_MDT_OUTSIDE);
	assert(marble_mdt_place(&image, 2, 0x90000000, 0x4000, &at) == MARBLE_MDT_OUTSIDE);
	assert(marble_mdt_place(&image, UINT32_MAX, 0, 0x4000, &at) == MARBLE_MDT_OUTSIDE);
	assert(marble_mdt_place(&image, 1, UINT64_MAX, 1, &at) == MARBLE_MDT_OUTSIDE);
	assert(marble_mdt_place(&packed_image, 1, 0, 0x4000, &at) == MARBLE_MDT_OUTSIDE);
	image.relocatable = 0;
	assert(marble_mdt_place(&image, 1, 0x1000, 0x20, &at) == 0 && at == 0);
	assert(marble_mdt_place(&image, 1, 0x1001, 0x4000, &at) == MARBLE_MDT_OUTSIDE);
	image.relocatable = 1;

	marble_mdt_split_t split;
	assert(marble_mdt_split(&split, bytes, header) == 0);
	assert(split.count == 3 && split.size == FILE_BYTES);
	struct pieces pieces = {
		.part = {
			{ bytes, header, 0, 0 },
			{ bytes + 0x200, 0x10, 0, 0 },
			{ bytes + 0x220, 0x20, 0, 0 },
		},
		.fail = -1,
	};
	uint8_t joined[FILE_BYTES], expected[FILE_BYTES] = { 0 };
	memcpy(expected, bytes, header);
	memcpy(expected + 0x200, bytes + 0x200, 0x10);
	memcpy(expected + 0x220, bytes + 0x220, 0x20);
	memset(joined, 0x5a, sizeof(joined));
	assert(marble_mdt_split_read(&split, read_piece, &pieces, 0, joined, sizeof(joined)) == 0);
	assert(pieces.seen == 7 && !memcmp(joined, expected, sizeof(joined)));
	/* Cross header->gap, gap->load, load->gap->hash, and every byte range. */
	for (size_t start = 0; start < sizeof(joined); start++) {
		const size_t take = sizeof(joined) - start;
		assert(marble_mdt_split_read(&split, read_piece, &pieces, start, joined, take) == 0);
		assert(!memcmp(joined, expected + start, take));
	}
	for (int piece = 0; piece < 3; piece++) {
		pieces.fail = piece;
		assert(marble_mdt_split_read(&split, read_piece, &pieces, 0, joined, sizeof(joined))
		    == MARBLE_MDT_READ_ERROR);
	}
	pieces.fail = -1;
	assert(marble_mdt_split_read(&split, read_piece, &pieces, split.size, NULL, 0) == 0);
	assert(marble_mdt_split_read(&split, read_piece, &pieces, split.size, joined, 1)
	    == MARBLE_MDT_OUTSIDE);
	assert(marble_mdt_split_read(&split, read_piece, &pieces, UINT64_MAX, joined, 2)
	    == MARBLE_MDT_OUTSIDE);
	pieces.part[1].n--;
	assert(marble_mdt_split_read(&split, read_piece, &pieces, 0x200, joined, 0x10)
	    == MARBLE_MDT_READ_ERROR);

	for (int fail = 1; fail <= 2; fail++) {
		struct blob bad = blob;
		bad.fail = fail;
		assert(marble_mdt_metadata(&image, read_blob, &bad, meta, sizeof(meta))
		    == MARBLE_MDT_READ_ERROR);
	}
	marble_mdt_witness(witness);
	marble_mdt_witness(NULL);
	puts("PASS: full joined bytes, per-piece callback, zero gaps, packed metadata and placement");
}

static void
expect_bad(const uint8_t *bytes, size_t size, int result)
{
	struct blob b = { bytes, size, 0, 0 };
	marble_mdt_image_t image;
	memset(&image, 0xa5, sizeof(image));
	assert(marble_mdt_parse(&image, size, read_blob, &b) == result);
	assert(image.count == 0 && image.hash == -1);
	assert(marble_mdt_metadata_size(&image) == 0 && marble_mdt_span(&image) == 0);
}

static void
test_bad(const uint8_t *original)
{
	const int wide = original[4] == 2;
	const size_t eh = wide ? 64 : 52, ph = wide ? 56 : 32;
	const size_t filesz = wide ? 32 : 16, memsz = wide ? 40 : 20;
	const size_t paddr = wide ? 24 : 12, off = wide ? 8 : 4, flags = wide ? 4 : 24;
	const unsigned width = wide ? 8 : 4;
	uint8_t bad[FILE_BYTES];
	marble_mdt_split_t split;
#define RESET() memcpy(bad, original, sizeof(bad))
	RESET(); bad[0] = 0; expect_bad(bad, sizeof(bad), MARBLE_MDT_NOT_ELF);
	RESET(); bad[5] = 2; expect_bad(bad, sizeof(bad), MARBLE_MDT_NOT_ELF);
	RESET(); bad[6] = 0; expect_bad(bad, sizeof(bad), MARBLE_MDT_NOT_ELF);
	RESET(); put(bad, wide ? 54 : 42, 1, 2);
	expect_bad(bad, sizeof(bad), MARBLE_MDT_BAD_HEADERS);
	RESET(); put(bad, wide ? 56 : 44, 65, 2);
	expect_bad(bad, sizeof(bad), MARBLE_MDT_TOO_MANY);
	assert(marble_mdt_split(&split, bad, sizeof(bad)) == MARBLE_MDT_TOO_MANY);
	assert(split.count == 0);
	RESET(); put(bad, wide ? 32 : 28, UINT64_MAX, width);
	expect_bad(bad, sizeof(bad), MARBLE_MDT_BAD_HEADERS);
	RESET(); put(bad, eh + filesz, 1, width);
	expect_bad(bad, sizeof(bad), MARBLE_MDT_BAD_HEADERS);
	RESET(); put(bad, eh + ph + memsz, 1, width);
	expect_bad(bad, sizeof(bad), MARBLE_MDT_BAD_HEADERS);
	RESET(); put(bad, eh + 2 * ph + flags, 0, 4);
	expect_bad(bad, sizeof(bad), MARBLE_MDT_NO_HASH);
	RESET(); put(bad, eh + 2 * ph + filesz, 0, width);
	expect_bad(bad, sizeof(bad), MARBLE_MDT_BAD_HEADERS);
	RESET(); put(bad, eh + ph, 0, 4);
	expect_bad(bad, sizeof(bad), MARBLE_MDT_NO_SEGMENTS);
	RESET(); put(bad, eh + ph + off, eh, width);
	assert(marble_mdt_split(&split, bad, sizeof(bad)) == MARBLE_MDT_BAD_HEADERS);
	assert(split.count == 0);
	/* A fourth segment overlaps load #1 in physical memory. */
	RESET(); memcpy(bad + eh + 3 * ph, bad + eh + ph, ph);
	put(bad, wide ? 56 : 44, 4, 2);
	put(bad, eh + filesz, eh + 4 * ph, width);
	put(bad, eh + 3 * ph + paddr, 0x1008, width);
	expect_bad(bad, sizeof(bad), MARBLE_MDT_BAD_HEADERS);
	if (wide) {
		RESET(); put(bad, eh + ph + paddr, UINT64_MAX - 0x10, 8);
		expect_bad(bad, sizeof(bad), MARBLE_MDT_BAD_HEADERS);
		RESET(); put(bad, eh + ph + paddr, UINT64_MAX - 0x100, 8);
		expect_bad(bad, sizeof(bad), MARBLE_MDT_BAD_HEADERS); /* page-round overflow */
		RESET(); put(bad, eh + ph + off, UINT64_MAX - 1, 8);
		expect_bad(bad, sizeof(bad), MARBLE_MDT_BAD_HEADERS);
		assert(marble_mdt_split(&split, bad, sizeof(bad)) == MARBLE_MDT_BAD_HEADERS);
	}
	struct blob blob = { original, FILE_BYTES, 0, 0 };
	marble_mdt_image_t image;
	assert(marble_mdt_parse(&image, FILE_BYTES, read_blob, &blob) == 0);
	uint8_t out[512];
	uint64_t at;
	assert(marble_mdt_parse(NULL, 0, read_blob, &blob) == MARBLE_MDT_READ_ERROR);
	assert(marble_mdt_parse(&image, 0, NULL, &blob) == MARBLE_MDT_READ_ERROR);
	assert(marble_mdt_metadata(NULL, read_blob, &blob, out, sizeof(out)) == MARBLE_MDT_BAD_HEADERS);
	assert(marble_mdt_place(NULL, 0, 0, 0, &at) == MARBLE_MDT_OUTSIDE);
	assert(marble_mdt_span(NULL) == 0 && marble_mdt_metadata_size(NULL) == 0);
	assert(marble_mdt_parse(&image, FILE_BYTES, read_blob, &blob) == 0);
	assert(marble_mdt_metadata(&image, NULL, &blob, out, sizeof(out)) == MARBLE_MDT_BAD_HEADERS);
	assert(marble_mdt_metadata(&image, read_blob, &blob, NULL, sizeof(out)) == MARBLE_MDT_BAD_HEADERS);
	assert(marble_mdt_place(&image, 1, 0, 0x4000, NULL) == MARBLE_MDT_OUTSIDE);
	for (int hash = -2; hash <= (int)MARBLE_MDT_MAX_SEGMENTS + 1; hash++) {
		image.hash = hash;
		if (hash == 2) {
			continue;
		}
		assert(marble_mdt_metadata_size(&image) == 0);
		assert(marble_mdt_metadata(&image, read_blob, &blob, out, sizeof(out)) == MARBLE_MDT_BAD_HEADERS);
	}
	image.hash = 2;
	image.max_address = UINT64_MAX;
	assert(marble_mdt_span(&image) == 0);
	image.count = UINT32_MAX;
	assert(marble_mdt_metadata_size(&image) == 0);
	assert(marble_mdt_split(&split, original, eh + 3 * ph) == 0);
	split.count = UINT32_MAX;
	assert(marble_mdt_split_read(&split, read_piece, NULL, 0, out, 1) == MARBLE_MDT_OUTSIDE);
	assert(marble_mdt_split(&split, original, eh + 3 * ph) == 0);
	split.piece[1].offset = UINT64_MAX;
	assert(marble_mdt_split_read(&split, read_piece, NULL, 0, out, 1) == MARBLE_MDT_BAD_HEADERS);
#undef RESET
	puts("PASS: malformed/null/hash/count/overlap/overflow descriptors fail closed");
}

static void
test_mutations(const uint8_t *original)
{
	uint8_t bytes[FILE_BYTES];
	for (size_t n = 0; n <= sizeof(bytes); n++) {
		struct blob b = { original, n, 0, 0 };
		marble_mdt_image_t image;
		marble_mdt_split_t split;
		int rc = marble_mdt_parse(&image, n, read_blob, &b);
		assert(b.calls <= MARBLE_MDT_MAX_SEGMENTS + 1);
		if (rc) {
			assert(image.count == 0 && image.hash == -1);
		}
		(void)marble_mdt_split(&split, original, n);
	}
	for (unsigned i = 0; i < 8192; i++) {
		memcpy(bytes, original, sizeof(bytes));
		size_t at = ((size_t)i * 97u) % sizeof(bytes);
		bytes[at] ^= (uint8_t)(1u + (i / sizeof(bytes)) % 255u);
		struct blob b = { bytes, sizeof(bytes), 0, 0 };
		marble_mdt_image_t image;
		marble_mdt_split_t split;
		int rc = marble_mdt_parse(&image, b.n, read_blob, &b);
		if (!rc) {
			uint8_t meta[512];
			(void)marble_mdt_metadata(&image, read_blob, &b, meta, sizeof(meta));
			uint64_t offset;
			for (unsigned j = 0; j < image.count; j++) {
				(void)marble_mdt_place(&image, j, 0x90000000, 0x10000, &offset);
			}
		}
		assert(b.calls <= 2 * MARBLE_MDT_MAX_SEGMENTS + 4);
		(void)marble_mdt_split(&split, bytes, sizeof(bytes));
	}
	puts("PASS: all 577 truncation lengths and 8192 deterministic header mutations under sanitizers");
}

int
main(int argc, char **argv)
{
	assert(argc == 2);
	FILE *f = fopen(argv[1], "rb");
	assert(f);
	uint8_t bytes[FILE_BYTES];
	assert(fread(bytes, 1, sizeof(bytes), f) == sizeof(bytes));
	assert(fgetc(f) == EOF);
	fclose(f);
	test_valid(bytes, sizeof(bytes));
	test_bad(bytes);
	test_mutations(bytes);
	return 0;
}
