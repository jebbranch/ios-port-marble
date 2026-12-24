/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#ifndef _BSD_DEV_MARBLE_MODEM_READY_H_
#define _BSD_DEV_MARBLE_MODEM_READY_H_

#include "marble_qcom_ipc.h"

#define MARBLE_MODEM_READY_ITEM 435u
#define MARBLE_MODEM_READY_BIT (1u << 1)
#define MARBLE_MODEM_FATAL_BIT (1u << 0)

enum {
	MARBLE_MODEM_READY_OK = 0,
	MARBLE_MODEM_READY_ARGUMENT = -20,
	MARBLE_MODEM_READY_ITEM_RANGE = -21,
	MARBLE_MODEM_READY_UNSTABLE = -22,
	MARBLE_MODEM_READY_HEADER = -23,
	MARBLE_MODEM_READY_NO_ENTRY = -24,
};

typedef struct {
	int rc;
	uint32_t part_offset, part_size, cacheline;
	uint32_t uncached_free, cached_free;
	uint32_t item_offset, item_size;
	uint32_t header[5];
	int index;
	uint32_t value;
} marble_modem_ready_snapshot_t;

typedef struct {
	uint32_t samples, valid_samples;
	uint32_t saw_clear, fresh_ready, fatal_seen;
} marble_modem_ready_track_t;

/* No allocations, writes to SMEM, physical mapping, IPCC or waits. A valid
 * snapshot means two observations agreed, without a remote sequence lock.
 * The caller owns the mapping and must bound this work in time. */
int marble_modem_ready_snapshot(const marble_smem_t *,
    marble_modem_ready_snapshot_t *);

/* Only a valid pre-AUTH clear bit or a valid post-AUTH clear sample can
 * establish the clear side of a subsequent ready edge. Missing/invalid
 * baseline data never establishes freshness. */
void marble_modem_ready_track_init(marble_modem_ready_track_t *,
    const marble_modem_ready_snapshot_t *);
void marble_modem_ready_track_sample(marble_modem_ready_track_t *,
    const marble_modem_ready_snapshot_t *);

#endif
