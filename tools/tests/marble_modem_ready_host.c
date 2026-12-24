/* Synthetic SMEM only. This harness never maps a physical address. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "marble_modem_ready.h"

enum {
	SMEM_BYTES = 0x4000,
	PART_OFFSET = 0x100,
	PART_BYTES = 0x1000,
	TOC_OFFSET = SMEM_BYTES - 0x1000,
	ITEM_HEADER = PART_OFFSET + 32,
	ITEM_OFFSET = ITEM_HEADER + 16,
	ITEM_SIZE = 344,
};

static union {
	uint32_t align;
	uint8_t bytes[SMEM_BYTES];
} backing;
static uint8_t saved[SMEM_BYTES];
static int injection;
static int locate_calls;

static void
put32(uint32_t offset, uint32_t value)
{
	assert(!(offset & 3) && offset <= SMEM_BYTES - 4);
	memcpy(backing.bytes + offset, &value, sizeof(value));
}

static uint32_t
get32(uint32_t offset)
{
	uint32_t value;
	memcpy(&value, backing.bytes + offset, sizeof(value));
	return value;
}

static void
fixture(uint32_t value)
{
	memset(&backing, 0, sizeof(backing));
	put32(TOC_OFFSET, 0x434f5424u);
	put32(TOC_OFFSET + 4, 1);
	put32(TOC_OFFSET + 8, 1);
	put32(TOC_OFFSET + 32, PART_OFFSET);
	put32(TOC_OFFSET + 36, PART_BYTES);
	put32(TOC_OFFSET + 44, 1u << 16);
	put32(TOC_OFFSET + 48, 32);
	put32(PART_OFFSET, 0x54525024u);
	put32(PART_OFFSET + 4, 1u << 16);
	put32(PART_OFFSET + 8, PART_BYTES);
	put32(PART_OFFSET + 12, 32 + 16 + ITEM_SIZE);
	put32(PART_OFFSET + 16, PART_BYTES);
	put32(ITEM_HEADER, (MARBLE_MODEM_READY_ITEM << 16) | 0xa5a5u);
	put32(ITEM_HEADER + 4, ITEM_SIZE);
	put32(ITEM_OFFSET, MARBLE_SMP2P_MAGIC);
	put32(ITEM_OFFSET + 4, MARBLE_SMP2P_VERSION | (1u << 8));
	put32(ITEM_OFFSET + 8, 1);
	put32(ITEM_OFFSET + 12, 16 | (1u << 16));
	memcpy(backing.bytes + ITEM_OFFSET + 20, "slave-kernel", 13);
	put32(ITEM_OFFSET + 36, value);
	injection = locate_calls = 0;
}

/* The test runner renames only the ready object's find dependency. This
 * wrapper injects a remote change between copy passes, leaving production
 * code free of test hooks and exercising its real unstable-input branch. */
int
ready_test_smem_find(const marble_smem_t *s, const marble_smem_partition_t *p,
    uint16_t item, uint32_t *offset, uint32_t *size)
{
	locate_calls++;
	if (locate_calls == 2 && injection == 1) {
		put32(ITEM_OFFSET + 36, 2);
	}
	if (locate_calls == 2 && injection == 2) {
		put32(PART_OFFSET + 12, get32(PART_OFFSET + 12) + 16);
	}
	int rc = marble_smem_find(s, p, item, offset, size);
	if (locate_calls == 2 && injection == 3 && !rc) {
		*size -= 4;
	}
	if (locate_calls == 2 && injection == 4) {
		return MARBLE_SMEM_MISSING;
	}
	return rc;
}

static int
sample(marble_modem_ready_snapshot_t *out)
{
	marble_smem_t smem = {backing.bytes, SMEM_BYTES};
	return marble_modem_ready_snapshot(&smem, out);
}

static void
test_snapshot(void)
{
	marble_modem_ready_snapshot_t out;
	fixture(2);
	memcpy(saved, backing.bytes, SMEM_BYTES);
	assert(sample(&out) == MARBLE_MODEM_READY_OK);
	assert(out.rc == 0 && out.index == 0 && out.value == 2);
	assert(out.part_offset == PART_OFFSET && out.part_size == PART_BYTES);
	assert(out.cacheline == 32 && out.uncached_free == 32 + 16 + ITEM_SIZE);
	assert(out.cached_free == PART_BYTES && out.item_offset == ITEM_OFFSET);
	assert(out.item_size == ITEM_SIZE && out.header[0] == MARBLE_SMP2P_MAGIC);
	assert(out.header[1] == (MARBLE_SMP2P_VERSION | 1u << 8));
	assert(!memcmp(saved, backing.bytes, SMEM_BYTES));
	assert(locate_calls == 3);

	fixture(0);
	put32(TOC_OFFSET + 44, 1); /* Reversed partition hosts remain valid. */
	put32(PART_OFFSET + 4, 1);
	assert(sample(&out) == 0 && out.value == 0);
	puts("PASS: complete read-only MPSS snapshot and reversed partition hosts");
}

static void
test_invalid(void)
{
	marble_modem_ready_snapshot_t out;
	marble_smem_t invalid = {backing.bytes, SMEM_BYTES};
	assert(marble_modem_ready_snapshot(NULL, &out) == MARBLE_MODEM_READY_ARGUMENT);
	assert(out.index == -1 && out.rc == MARBLE_MODEM_READY_ARGUMENT);
	assert(marble_modem_ready_snapshot(&invalid, NULL) == MARBLE_MODEM_READY_ARGUMENT);
	invalid.base++;
	assert(marble_modem_ready_snapshot(&invalid, &out) == MARBLE_MODEM_READY_ARGUMENT);
	invalid.base--;
	invalid.size--;
	assert(marble_modem_ready_snapshot(&invalid, &out) == MARBLE_MODEM_READY_ARGUMENT);
	invalid.size = 0x1000;
	assert(marble_modem_ready_snapshot(&invalid, &out) == MARBLE_MODEM_READY_ARGUMENT);

	fixture(0);
	put32(TOC_OFFSET, 0);
	assert(sample(&out) == MARBLE_SMEM_NO_TABLE);
	fixture(0);
	put32(TOC_OFFSET + 44, 2u << 16);
	assert(sample(&out) == MARBLE_SMEM_NO_PARTITION);
	fixture(0);
	put32(PART_OFFSET, 0);
	assert(sample(&out) == MARBLE_SMEM_BAD_PARTITION);
	fixture(0);
	put32(ITEM_HEADER, (436u << 16) | 0xa5a5u);
	assert(sample(&out) == MARBLE_SMEM_MISSING);
	fixture(0);
	put32(ITEM_HEADER + 4, 336);
	put32(PART_OFFSET + 12, 32 + 16 + 336);
	assert(sample(&out) == MARBLE_MODEM_READY_ITEM_RANGE);
	fixture(0);
	put32(ITEM_HEADER + 8, 1u << 16);
	put32(PART_OFFSET + 12, 32 + 16 + ITEM_SIZE + 1);
	assert(sample(&out) == MARBLE_MODEM_READY_ITEM_RANGE);

	const uint32_t bad_header[][2] = {
		{0, 0}, {4, 2}, {8, 2}, {12, 17u | (1u << 16)},
		{12, 16u | (17u << 16)},
	};
	for (unsigned i = 0; i < sizeof(bad_header) / sizeof(bad_header[0]); i++) {
		fixture(0);
		put32(ITEM_OFFSET + bad_header[i][0], bad_header[i][1]);
		assert(sample(&out) == MARBLE_MODEM_READY_HEADER);
	}
	fixture(0);
	backing.bytes[ITEM_OFFSET + 20] = 'X';
	assert(sample(&out) == MARBLE_MODEM_READY_NO_ENTRY);
	fixture(0);
	memset(backing.bytes + ITEM_OFFSET + 20, 'X', 16);
	assert(sample(&out) == MARBLE_MODEM_READY_NO_ENTRY);
	puts("PASS: invalid, missing, short, unaligned and malformed SMEM/SMP2P inputs");
}

static void
test_unstable(void)
{
	marble_modem_ready_snapshot_t out;
	for (int i = 1; i <= 4; i++) {
		fixture(0);
		injection = i;
		assert(sample(&out) == MARBLE_MODEM_READY_UNSTABLE);
		assert(out.rc == MARBLE_MODEM_READY_UNSTABLE && out.index == -1);
	}
	puts("PASS: remote value, allocator, item-size and lookup changes rejected");
}

static void
test_track(void)
{
	marble_modem_ready_snapshot_t clear = {0}, ready = {0}, invalid = {0};
	marble_modem_ready_snapshot_t fatal = {0};
	marble_modem_ready_track_t track;
	ready.value = MARBLE_MODEM_READY_BIT;
	fatal.value = MARBLE_MODEM_FATAL_BIT;
	invalid.rc = MARBLE_SMEM_MISSING;
	marble_modem_ready_track_init(&track, &clear);
	assert(track.saw_clear && !track.samples && !track.fresh_ready);
	marble_modem_ready_track_sample(&track, &ready);
	assert(track.samples == 1 && track.valid_samples == 1 && track.fresh_ready);

	marble_modem_ready_track_init(&track, &ready);
	marble_modem_ready_track_sample(&track, &ready);
	assert(!track.saw_clear && !track.fresh_ready); /* Retained ready is ambiguous. */
	marble_modem_ready_track_sample(&track, &clear);
	marble_modem_ready_track_sample(&track, &ready);
	assert(track.fresh_ready);

	marble_modem_ready_track_init(&track, &invalid);
	marble_modem_ready_track_sample(&track, &ready);
	assert(!track.saw_clear && !track.fresh_ready); /* Missing is not a clear bit. */
	marble_modem_ready_track_sample(&track, &invalid);
	assert(track.samples == 2 && track.valid_samples == 1 && !track.fresh_ready);
	marble_modem_ready_track_sample(&track, &fatal);
	assert(track.fatal_seen && track.saw_clear);
	marble_modem_ready_track_sample(&track, &ready);
	assert(track.fresh_ready && track.fatal_seen);
	marble_modem_ready_track_init(&track, NULL);
	marble_modem_ready_track_sample(&track, &ready);
	assert(!track.fresh_ready && !track.fatal_seen);
	marble_modem_ready_track_init(NULL, &ready);
	marble_modem_ready_track_sample(NULL, &ready);
	marble_modem_ready_track_sample(&track, NULL);
	puts("PASS: fresh ready requires a valid clear-to-set observation, fatal retained separately");
}

int
main(void)
{
	test_snapshot();
	test_invalid();
	test_unstable();
	test_track();
	return 0;
}
