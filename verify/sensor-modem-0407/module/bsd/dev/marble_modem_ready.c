/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include "marble_modem_ready.h"

#include <string.h>

static void
ready_read_barrier(void)
{
#if defined(__aarch64__) && defined(KERNEL)
	__asm__ volatile("dmb oshld" ::: "memory");
#else
	__asm__ volatile("" ::: "memory");
#endif
}

static int
ready_locate(const marble_smem_t *smem, marble_modem_ready_snapshot_t *out)
{
	marble_smem_partition_t part;
	int rc = marble_smem_partition(smem, 0, 1, &part);
	if (rc) {
		return rc;
	}
	out->part_offset = part.offset;
	out->part_size = part.size;
	out->cacheline = part.cacheline;
	out->uncached_free = marble_smem_read32(smem, part.offset + 12);
	out->cached_free = marble_smem_read32(smem, part.offset + 16);
	rc = marble_smem_find(smem, &part, MARBLE_MODEM_READY_ITEM,
	    &out->item_offset, &out->item_size);
	if (rc) {
		return rc;
	}
	/* The SMP2P codec operates on the full 16-entry object. Validate its
	 * extent and alignment here before exposing a pointer to that codec. */
	if ((out->item_offset & 3u) ||
	    out->item_size < MARBLE_SMP2P_ITEM_BYTES ||
	    out->item_offset > smem->size ||
	    out->item_size > smem->size - out->item_offset ||
	    out->item_offset < part.offset ||
	    out->item_offset - part.offset > part.size ||
	    out->item_size > part.size - (out->item_offset - part.offset)) {
		return MARBLE_MODEM_READY_ITEM_RANGE;
	}
	return MARBLE_MODEM_READY_OK;
}

static int
ready_same_location(const marble_modem_ready_snapshot_t *a,
    const marble_modem_ready_snapshot_t *b)
{
	return a->part_offset == b->part_offset && a->part_size == b->part_size &&
	       a->cacheline == b->cacheline &&
	       a->uncached_free == b->uncached_free && a->cached_free == b->cached_free &&
	       a->item_offset == b->item_offset && a->item_size == b->item_size;
}

static void
ready_copy_words(const marble_smem_t *smem, uint32_t offset,
    uint32_t words[MARBLE_SMP2P_ITEM_BYTES / sizeof(uint32_t)])
{
	for (uint32_t i = 0; i < MARBLE_SMP2P_ITEM_BYTES / sizeof(uint32_t); i++) {
		words[i] = marble_smem_read32(smem, offset + i * sizeof(uint32_t));
	}
}

int
marble_modem_ready_snapshot(const marble_smem_t *smem,
    marble_modem_ready_snapshot_t *out)
{
	uint32_t first[MARBLE_SMP2P_ITEM_BYTES / sizeof(uint32_t)];
	uint32_t second[MARBLE_SMP2P_ITEM_BYTES / sizeof(uint32_t)];
	marble_modem_ready_snapshot_t check;
	marble_smp2p_t edge;
	int rc;

	if (!out) {
		return MARBLE_MODEM_READY_ARGUMENT;
	}
	memset(out, 0, sizeof(*out));
	out->index = -1;
	out->rc = MARBLE_MODEM_READY_ARGUMENT;
	if (!smem || !smem->base || ((uintptr_t)smem->base & 3u) ||
	    smem->size < 0x2000 || (smem->size & 0xfffu)) {
		return out->rc;
	}
	ready_read_barrier();
	rc = ready_locate(smem, out);
	if (rc) {
		out->rc = rc;
		return rc;
	}
	ready_copy_words(smem, out->item_offset, first);
	memcpy(out->header, first, sizeof(out->header));
	ready_read_barrier();
	memset(&check, 0, sizeof(check));
	rc = ready_locate(smem, &check);
	if (rc || !ready_same_location(out, &check)) {
		out->rc = MARBLE_MODEM_READY_UNSTABLE;
		return out->rc;
	}
	ready_copy_words(smem, check.item_offset, second);
	ready_read_barrier();
	memset(&check, 0, sizeof(check));
	rc = ready_locate(smem, &check);
	if (rc || !ready_same_location(out, &check) ||
	    memcmp(first, second, sizeof(first))) {
		out->rc = MARBLE_MODEM_READY_UNSTABLE;
		return out->rc;
	}
	if (marble_smp2p_check_in(first, 0, 1)) {
		out->rc = MARBLE_MODEM_READY_HEADER;
		return out->rc;
	}
	memset(&edge, 0, sizeof(edge));
	edge.in = first;
	edge.local_pid = 0;
	edge.remote_pid = 1;
	out->index = marble_smp2p_find_in(&edge, "slave-kernel");
	if (out->index < 0) {
		out->rc = MARBLE_MODEM_READY_NO_ENTRY;
		return out->rc;
	}
	out->value = marble_smp2p_in_value(&edge, out->index);
	out->rc = MARBLE_MODEM_READY_OK;
	return out->rc;
}

void
marble_modem_ready_track_init(marble_modem_ready_track_t *track,
    const marble_modem_ready_snapshot_t *preauth)
{
	if (!track) {
		return;
	}
	memset(track, 0, sizeof(*track));
	if (preauth && preauth->rc == MARBLE_MODEM_READY_OK) {
		track->saw_clear = !(preauth->value & MARBLE_MODEM_READY_BIT);
	}
}

void
marble_modem_ready_track_sample(marble_modem_ready_track_t *track,
    const marble_modem_ready_snapshot_t *sample)
{
	if (!track || !sample) {
		return;
	}
	track->samples++;
	if (sample->rc != MARBLE_MODEM_READY_OK) {
		return;
	}
	track->valid_samples++;
	track->fatal_seen |= !!(sample->value & MARBLE_MODEM_FATAL_BIT);
	if (!(sample->value & MARBLE_MODEM_READY_BIT)) {
		track->saw_clear = 1;
	} else if (track->saw_clear) {
		track->fresh_ready = 1;
	}
}
