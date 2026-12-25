/* In-process MPSS peer. The only "MMIO" in this test is the two mock pages. */
static QcomGlink peer;
static QcomGlinkChannel *peer_channel;
static QcomQrtr peer_router;
static uint8_t peer_store[4 * 512];
static unsigned peer_kicks, dms_requests;

enum { IPCC_SEND_WORD = 0x0c / sizeof(uint32_t) };

static void check_doorbell(uint32_t expected) {
  /* Check every other word, including the old erroneous offset of zero. */
  for (unsigned i = 0; i < PAGE_SIZE / sizeof(uint32_t); ++i)
    assert(ipcc_page[i] == (i == IPCC_SEND_WORD ? expected : 0xa5a5a5a5u));
}

static void mock_partition(void) {
  enum { TOC = sizeof(smem_bytes) - 0x1000, BASE = 0xdf000, SIZE = 0x7c000 };
  const marble_smem_t s = {smem_bytes, sizeof(smem_bytes)};
  memset(smem_bytes, 0, sizeof(smem_bytes));
  marble_smem_write32(&s, TOC, 0x434f5424u);
  marble_smem_write32(&s, TOC + 4, 1);
  marble_smem_write32(&s, TOC + 8, 1);
  marble_smem_write32(&s, TOC + 32, BASE);
  marble_smem_write32(&s, TOC + 36, SIZE);
  marble_smem_write32(&s, TOC + 44, 1u << 16);
  marble_smem_write32(&s, TOC + 48, 32);
  marble_smem_write32(&s, BASE, 0x54525024u);
  marble_smem_write32(&s, BASE + 4, 1u << 16);
  marble_smem_write32(&s, BASE + 8, SIZE);
  marble_smem_write32(&s, BASE + 12, 32);
  marble_smem_write32(&s, BASE + 16, SIZE);
}

static int peer_send(void *ctx, const uint8_t *packet, uint32_t length) {
  (void)ctx;
  return qcom_glink_send(&peer, peer_channel, packet, length);
}

#ifdef MARBLE_MODEM_LOCATOR_PORT
enum { PEER_LOCATOR_CLIENT = 0x4701 };
static unsigned locator_requests, locator_replies;

/* The MPSS client has a private source port, never a NEW_SERVER of its own.
 * Check the wire bytes independently of the locator's encoder. */
static void peer_observe_locator(const uint8_t *data, uint32_t length) {
  assert(length >= QCOM_QRTR_HEADER);
  const uint32_t type = marble_dms_le32(data + 4);
  const uint8_t *body = data + QCOM_QRTR_HEADER;
  if (type == QCOM_QRTR_NEW_SERVER && length >= QCOM_QRTR_HEADER + 20 &&
      marble_dms_le32(body + 4) == 0x40) {
    const int index = qcom_qrtr_find_remote(&peer_router, 0x40);
    assert(peer_router.hello_received && index >= 0);
    assert(peer_router.remote[index].instance == 0x101);
    assert(peer_router.remote[index].node == 1 && peer_router.remote[index].port == 1);
    assert(MARBLE_MODEM_LOCATOR_PORT == 1 && !locator_requests);
    assert(marble_dms_le32(data + 8) == 1 && marble_dms_le32(data + 24) == 0);
    assert(marble_dms_le32(data + 12) == QCOM_QRTR_PORT_CTRL);
    assert(marble_dms_le32(data + 28) == QCOM_QRTR_PORT_CTRL);
    assert(marble_dms_le32(data + 20) == 20 && marble_dms_le32(body) == type);
    const uint8_t request[] = {
      0, 0x34, 0x12, 0x21, 0, 21, 0,
      1, 11, 0, 't','m','s','/','s','e','r','v','r','e','g',
      0x10, 4, 0, 0, 0, 0, 0, /* domain offset 0 */
    };
    assert(qcom_qrtr_send_data(&peer_router, PEER_LOCATOR_CLIENT, 1, 1,
                               request, sizeof(request)) == 0);
    ++locator_requests;
  } else if (type == QCOM_QRTR_DATA && marble_dms_le32(data + 28) == PEER_LOCATOR_CLIENT) {
    const uint8_t expected[] = {
      2, 0x34, 0x12, 0x21, 0, 48, 0,
      2, 4, 0, 0, 0, 0, 0, /* success */
      0x10, 2, 0, 1, 0, 0x11, 2, 0, 1, 0, /* one domain, revision 1 */
      0x12, 28, 0, 1, 17, 'm','s','m','/','m','o','d','e','m','/','r','o','o','t','_','p','d',
      180, 0, 0, 0, 0, 0, 0, 0, 0, /* instance, data-valid, data */
    };
    _Static_assert(sizeof(expected) == 55, "MPSS domain response size");
    assert(locator_requests == 1 && !locator_replies && waits < 150);
    assert(marble_dms_le32(data + 8) == 1 && marble_dms_le32(data + 12) == 1);
    assert(marble_dms_le32(data + 24) == 0 && marble_dms_le32(data + 20) == sizeof(expected));
    assert(length == QCOM_QRTR_HEADER + 56 && body[55] == 0);
    assert(!memcmp(body, expected, sizeof(expected)));
    ++locator_replies;
  }
}
#endif

static void peer_receive(void *ctx, QcomGlinkChannel *channel,
    const uint8_t *data, uint32_t length) {
  (void)ctx;
  assert(channel == peer_channel);
  assert(qcom_qrtr_receive(&peer_router, data, length) == 0);
#ifdef MARBLE_MODEM_LOCATOR_PORT
  peer_observe_locator(data, length);
#endif
}

static void peer_nas(void *ctx, QcomQrtr *q, uint32_t port, uint32_t node,
    uint32_t from_port, const uint8_t *data, uint32_t length) {
  (void)ctx; (void)q; (void)port; (void)node;
  (void)from_port; (void)data; (void)length;
  assert(!"service discovery must not send NAS data");
}

static void peer_dms(void *ctx, QcomQrtr *q, uint32_t port, uint32_t node,
    uint32_t from_port, const uint8_t *data, uint32_t length) {
  (void)ctx;
  assert(port == 42 && node == 1 && from_port == 0x4200);
  assert(waits >= 10 && ++dms_requests == 1);
  assert(length == 7 && data[0] == 0 && (data[1] || data[2]));
  assert(data[3] == 0x2d && !data[4] && !data[5] && !data[6]);
  const uint8_t reply[] = {
    2, data[1], data[2], 0x2d, 0, 11, 0,
    2, 4, 0, 0, 0, 0, 0,  /* QMI result = success */
    1, 1, 0, 1,           /* synthetic operating mode */
  };
  assert(qcom_qrtr_send_data(q, port, node, from_port, reply, sizeof(reply)) == 0);
}

static void prepare_peer(void) {
  const marble_smem_t *s = &sa_modem_smem;
  marble_smem_partition_t p;
  uint32_t d, ds, t, ts, x, xs;
  assert(marble_smem_partition(s, 0, 1, &p) == 0);
  assert(marble_smem_find(s, &p, 478, &d, &ds) == 0 && ds >= 16);
  assert(marble_smem_find(s, &p, 479, &t, &ts) == 0 && ts >= 4096);
  assert(marble_smem_find(s, &p, 480, &x, &xs) == MARBLE_SMEM_MISSING);
  assert(marble_smem_alloc(s, &p, 480, 16384) == 0);
  assert(marble_smem_find(s, &p, 480, &x, &xs) == 0 && xs == 16384);
  volatile uint32_t *desc = (volatile uint32_t *)(s->base + d);
  QcomGlinkFifo tx = {&desc[3], &desc[2], s->base + x, xs};
  QcomGlinkFifo rx = {&desc[1], &desc[0], s->base + t, ts};
  qcom_glink_init(&peer, tx, rx, NULL, NULL);
  const QcomGlinkClient client = {NULL, peer_receive};
  peer_channel = qcom_glink_channel(&peer, "IPCRTR", 512, 4, peer_store, &client, NULL, 1);
  assert(peer_channel);
  qcom_qrtr_init(&peer_router, 0, peer_send, NULL);
  assert(qcom_qrtr_add_service(&peer_router, 3, 1, 37, peer_nas, NULL) == 0);
  assert(qcom_qrtr_add_service(&peer_router, 2, 1, 42, peer_dms, NULL) == 0);
}

static void poll_peer(void) {
  /* The peer never scans AP TX without the corresponding MPSS GLINK signal. */
  if (!ipcc_page[IPCC_SEND_WORD]) return;
  check_doorbell(0x20000u);
  ipcc_page[IPCC_SEND_WORD] = 0;
  peer_kicks++;
  assert(qcom_glink_poll(&peer) >= 0);
  /* Let the AP initiate HELLO and retry it if no remote intent was ready. */
}

static void test_active_glue(void) {
  reset_test();
  enabled = active = glink = 1;
  memset(ipcc_page, 0xa5, sizeof(ipcc_page));
  mock_partition();
  sa_modem_ready_prepare();
  assert(allocs == 1 && maps == 1 && snapshots == 1);
  assert(sa_modem_active_ring(NULL, 0x20002u) != 0);
  assert(sa_modem_glink_prepare() != 0 && !mmio_maps);
  assert(sa_modem_active_prepare() == 0 && allocs == 3 && mmio_maps == 2);
  assert(mutex_page[0] == 0);
  check_doorbell(0x20002u);
  assert(sa_modem_glink_prepare() == 0 && sa_modem_ipcrtr);
  check_doorbell(0x20000u);
  sa_modem_ready_capture(1);
  sa_modem_ready_auth = 1;
  sa_modem_ready_capture(2);
  prepare_peer();
  sa_modem_reset_if_requested(0);
  assert(reset_calls == 1 && frees == 1 && mmio_frees == 2);
  assert(!sa_modem_smem_win && !sa_modem_mutex && !sa_modem_ipcc);
  assert(sa_modem_active_ring(NULL, 0x20000u) != 0);
  assert(peer_kicks >= 3 && peer_channel->up && sa_modem_ipcrtr->up);
  assert(peer_router.hello_received && sa_modem_qrtr.hello_received);
  assert(sa_modem_qrtr.hello_sent && sa_modem_qrtr.remote_node == 0);
  assert(qcom_qrtr_find_remote(&sa_modem_qrtr, 3) >= 0);
  assert(!peer_router.rx_bad && !sa_modem_qrtr.rx_bad);
  assert(sa_modem_glink_result.rx_offset != 0 && sa_modem_glink_result.rx_size == 16384);
  assert(dms_requests == 1 && sa_modem_dms.sent && sa_modem_dms.matched);
  assert(sa_modem_dms.success && sa_modem_dms.mode == 1 && !sa_modem_dms.timeout);
#ifdef MARBLE_MODEM_LOCATOR_PORT
  assert(locator_requests == 1 && locator_replies == 1);
  assert(sa_modem_host.announcements == 1 && sa_modem_host.queries == 1 && sa_modem_host.replies == 1);
  assert(!sa_modem_host.count && !sa_modem_host.refused && !sa_modem_host.bad);
  assert(waits == 151 && wait_total == 15100 && !peer_router.tx_refused);
  puts("PASS: QRTR SERVREG_LOC 0x40:0x101, tms/servreg, MPSS root_pd 180, 55-byte reply within reset window");
#endif
  puts("PASS: gated IPCC SEND +0x0c, delayed item 480, IPCRTR, QRTR HELLO, NAS discovery, DMS GET_MODE and release");
}
