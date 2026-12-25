/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include "marble_modem_active.h"

#include <string.h>

static int
active_publish_out(volatile uint8_t *base, uint32_t offset, uint32_t size,
    uint32_t remote_pid)
{
    marble_smp2p_t out;
    if (!base || size < MARBLE_MODEM_ACTIVE_ITEM_BYTES) {
        return MARBLE_MODEM_ACTIVE_ITEM;
    }
    memset((void *)&out, 0, sizeof(out));
    marble_smp2p_init_out(&out, (volatile uint32_t *)(base + offset),
        MARBLE_SMEM_HOST_APPS, (uint16_t)remote_pid);
    if (marble_smp2p_add_entry(&out, "master-kernel") != 0) {
        return MARBLE_MODEM_ACTIVE_ITEM;
    }
    return MARBLE_MODEM_ACTIVE_OK;
}

int
marble_modem_active_prepare(const marble_smem_t *smem,
    const marble_modem_active_io_t *io, marble_modem_active_result_t *result)
{
    marble_smem_partition_t part;
    uint32_t out_offset = 0, out_size = 0;
    uint32_t in_offset = 0, in_size = 0;
    int rc, existed = 0, ring_rc = 0;

    if (!result) return MARBLE_MODEM_ACTIVE_ARGUMENT;
    memset(result, 0, sizeof(*result));
    result->rc = MARBLE_MODEM_ACTIVE_ARGUMENT;
    result->entry_index = -1;
    result->ring_rc = MARBLE_MODEM_ACTIVE_ARGUMENT;
    if (!smem || !io || !io->lock || !io->unlock || !io->ring ||
        !smem->base || smem->size < 0x2000) {
        return result->rc;
    }
    rc = marble_smem_partition(smem, MARBLE_SMEM_HOST_APPS,
        MARBLE_MODEM_ACTIVE_REMOTE_PID, &part);
    if (rc) {
        result->rc = MARBLE_MODEM_ACTIVE_PARTITION;
        return result->rc;
    }
    result->part_offset = part.offset;
    result->part_size = part.size;

    rc = marble_smem_find(smem, &part, MARBLE_MODEM_ACTIVE_OUT_ITEM,
        &out_offset, &out_size);
    if (!rc) {
        existed = 1;
    } else if (rc == MARBLE_SMEM_MISSING) {
        if (io->lock(io->context) != 0) {
            result->rc = MARBLE_MODEM_ACTIVE_LOCK;
            return result->rc;
        }
        rc = marble_smem_alloc(smem, &part, MARBLE_MODEM_ACTIVE_OUT_ITEM,
            MARBLE_MODEM_ACTIVE_ITEM_BYTES);
        io->unlock(io->context);
        if (rc && rc != MARBLE_SMEM_EXISTS) {
            result->rc = MARBLE_MODEM_ACTIVE_ALLOC;
            return result->rc;
        }
        rc = marble_smem_find(smem, &part, MARBLE_MODEM_ACTIVE_OUT_ITEM,
            &out_offset, &out_size);
        if (rc) {
            result->rc = MARBLE_MODEM_ACTIVE_ITEM;
            return result->rc;
        }
    } else {
        result->rc = MARBLE_MODEM_ACTIVE_ITEM;
        return result->rc;
    }
    result->out_existed = existed;
    result->out_offset = out_offset;
    result->out_size = out_size;
    rc = active_publish_out(smem->base, out_offset, out_size,
        MARBLE_MODEM_ACTIVE_REMOTE_PID);
    if (rc) {
        result->rc = rc;
        return rc;
    }
    marble_smem_find(smem, &part, MARBLE_MODEM_ACTIVE_IN_ITEM,
        &in_offset, &in_size);
    result->in_offset = in_offset;
    result->in_size = in_size;
    ring_rc = io->ring(io->context, MARBLE_MODEM_ACTIVE_IPCC_ID);
    result->ring_rc = ring_rc;
    if (ring_rc) {
        result->rc = MARBLE_MODEM_ACTIVE_RING;
        return result->rc;
    }
    result->entry_index = 0;
    result->rc = MARBLE_MODEM_ACTIVE_OK;
    return result->rc;
}
