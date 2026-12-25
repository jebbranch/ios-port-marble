/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#ifndef _BSD_DEV_MARBLE_MODEM_ACTIVE_H_
#define _BSD_DEV_MARBLE_MODEM_ACTIVE_H_

#include "marble_qcom_ipc.h"

#define MARBLE_MODEM_ACTIVE_OUT_ITEM 428u
#define MARBLE_MODEM_ACTIVE_IN_ITEM 435u
#define MARBLE_MODEM_ACTIVE_REMOTE_PID 1u
#define MARBLE_MODEM_ACTIVE_IPCC_ID ((2u << 16) | 2u)
#define MARBLE_MODEM_ACTIVE_ITEM_BYTES MARBLE_SMP2P_ITEM_BYTES

enum {
    MARBLE_MODEM_ACTIVE_OK = 0,
    MARBLE_MODEM_ACTIVE_ARGUMENT = -30,
    MARBLE_MODEM_ACTIVE_PARTITION = -31,
    MARBLE_MODEM_ACTIVE_LOCK = -32,
    MARBLE_MODEM_ACTIVE_ALLOC = -33,
    MARBLE_MODEM_ACTIVE_ITEM = -34,
    MARBLE_MODEM_ACTIVE_RING = -35,
};

typedef int (*marble_modem_active_lock_fn)(void *);
typedef void (*marble_modem_active_unlock_fn)(void *);
typedef int (*marble_modem_active_ring_fn)(void *, uint32_t);

typedef struct {
    marble_modem_active_lock_fn lock;
    marble_modem_active_unlock_fn unlock;
    marble_modem_active_ring_fn ring;
    void *context;
} marble_modem_active_io_t;

typedef struct {
    int rc;
    int out_existed;
    int entry_index;
    int ring_rc;
    uint32_t part_offset, part_size;
    uint32_t out_offset, out_size;
    uint32_t in_offset, in_size;
} marble_modem_active_result_t;

/* Create or reuse the AP outbound SMP2P item, publish master-kernel, then
 * ring the MPSS SMP2P doorbell. The caller owns the SMEM mapping and supplies
 * the TCSR mutex and IPCC operations. */
int marble_modem_active_prepare(const marble_smem_t *,
    const marble_modem_active_io_t *, marble_modem_active_result_t *);

#endif
