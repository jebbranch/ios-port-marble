#ifndef _BSD_DEV_MARBLE_MODEM_GLINK_H_
#define _BSD_DEV_MARBLE_MODEM_GLINK_H_
#include "marble_qcom_ipc.h"
#include "marble_modem_active.h"
#include "QcomGlink.h"
#define MARBLE_MODEM_GLINK_DESC 478u
#define MARBLE_MODEM_GLINK_TX 479u
#define MARBLE_MODEM_GLINK_RX 480u
#define MARBLE_MODEM_GLINK_TX_BYTES 0x8000u
typedef struct { int rc; uint32_t desc_offset, desc_size, tx_offset, tx_size, rx_offset, rx_size; int version_sent, version_agreed, poll_rc, ring_rc; } marble_modem_glink_result_t;
int marble_modem_glink_prepare(const marble_smem_t *, const marble_modem_active_io_t *, QcomGlink *, marble_modem_glink_result_t *);
int marble_modem_glink_poll(const marble_smem_t *, QcomGlink *, marble_modem_glink_result_t *);
#endif
