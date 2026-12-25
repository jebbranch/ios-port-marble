/* Synthetic GLINK FIFO test derived from UniXNU package/tests/charging_transport.c. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "QcomGlink.h"

enum { FIFO_BYTES = 1024 };

struct seen {
	unsigned up;
	unsigned down;
	unsigned messages;
	uint32_t length;
	uint8_t data[256];
};

static unsigned kicks_a;
static unsigned kicks_b;
static uint32_t descriptor[4];
static uint8_t fifo_a[FIFO_BYTES];
static uint8_t fifo_b[FIFO_BYTES];

static void
kick_a(void *context)
{
	(void)context;
	kicks_a++;
}

static void
kick_b(void *context)
{
	(void)context;
	kicks_b++;
}

static void
state(void *context, QcomGlinkChannel *channel, int up)
{
	(void)channel;
	struct seen *s = context;
	if (up) {
		s->up++;
	} else {
		s->down++;
	}
}

static void
receive(void *context, QcomGlinkChannel *channel, const uint8_t *data,
    uint32_t length)
{
	(void)channel;
	struct seen *s = context;
	s->messages++;
	s->length = length;
	assert(length <= sizeof(s->data));
	memcpy(s->data, data, length);
}

static void
settle(QcomGlink *a, QcomGlink *b)
{
	for (unsigned i = 0; i < 32; i++) {
		const int left = qcom_glink_poll(a);
		const int right = qcom_glink_poll(b);
		assert(left >= 0 && right >= 0);
		if (!left && !right && i > 2) {
			return;
		}
	}
	assert(!"GLINK endpoints did not settle");
}

static void
test_transport(void)
{
	QcomGlink a, b;
	uint8_t store_a[4 * 256], store_b[4 * 256];
	memset(descriptor, 0xee, sizeof(descriptor));
	QcomGlinkFifo a_tx = {
		&descriptor[1], &descriptor[0], fifo_a, FIFO_BYTES
	};
	QcomGlinkFifo a_rx = {
		&descriptor[3], &descriptor[2], NULL, 0
	};
	QcomGlinkFifo b_tx = {
		&descriptor[3], &descriptor[2], fifo_b, FIFO_BYTES
	};
	QcomGlinkFifo b_rx = {
		&descriptor[1], &descriptor[0], fifo_a, FIFO_BYTES
	};
	qcom_glink_init(&a, a_tx, a_rx, kick_a, NULL);
	descriptor[3] = 0;
	descriptor[0] = 0;
	qcom_glink_init(&b, b_tx, b_rx, kick_b, NULL);
	const QcomGlinkClient client = { state, receive };
	struct seen seen_a = {0}, seen_b = {0};
	QcomGlinkChannel *ca = qcom_glink_channel(
	    &a, "IPCRTR", 256, 4, store_a, &client, &seen_a, 0);
	QcomGlinkChannel *cb = qcom_glink_channel(
	    &b, "IPCRTR", 256, 4, store_b, &client, &seen_b, 1);
	assert(ca && cb && ca->lcid == 1 && cb->lcid == 1);
	assert(qcom_glink_poll(&a) == 0 && kicks_a == 1);
	qcom_glink_set_rx(&a, fifo_b, FIFO_BYTES);
	settle(&a, &b);
	assert(a.version_agreed && b.version_agreed && ca->up && cb->up);
	assert(a.rx_version && a.rx_version_ack && a.rx_open && a.rx_open_ack);
	assert(b.rx_version && b.rx_version_ack && b.rx_open && b.rx_open_ack);
	assert(seen_a.up == 1 && seen_b.up == 1);

	uint8_t message[37];
	for (unsigned i = 0; i < sizeof(message); i++) {
		message[i] = (uint8_t)(i ^ 0xa5);
	}
	assert(qcom_glink_send(&b, cb, message, sizeof(message)) == QcomGlinkOk);
	settle(&a, &b);
	assert(seen_a.messages == 1 && seen_a.length == sizeof(message));
	assert(!memcmp(seen_a.data, message, sizeof(message)));
	assert(a.rx_data == 1 && b.tx_messages > 0);
	assert(qcom_glink_send(&a, ca, "ok", 2) == QcomGlinkOk);
	settle(&a, &b);
	assert(seen_b.messages == 1 && seen_b.length == 2);

	assert(qcom_glink_channel(NULL, "x", 1, 1, store_a, &client, NULL, 1) == NULL);
	assert(qcom_glink_channel(&a, NULL, 1, 1, store_a, &client, NULL, 1) == NULL);
	assert(qcom_glink_channel(&a,
	    "12345678901234567890123456789012", 1, 1, store_a, &client,
	    NULL, 1) == NULL);
	assert(qcom_glink_poll(NULL) == QcomGlinkArgument);
	QcomGlinkFifo bad = { NULL, NULL, NULL, 0 };
	assert(qcom_glink_rx_avail(NULL) == 0 && qcom_glink_tx_avail(&bad) == 0);
	descriptor[1] = FIFO_BYTES;
	descriptor[3] = FIFO_BYTES;
	assert(qcom_glink_rx_avail(&b_rx) == 0 && qcom_glink_tx_avail(&b_tx) == 0);
	puts("PASS: GLINK version/open/intents/data, wrap-safe bounds and argument checks");
}

static void
test_corrupt(void)
{
	QcomGlink g;
	uint32_t head = 0, tail = 0;
	uint8_t fifo[FIFO_BYTES] = { 0x77, 0, 0, 0, 0, 0, 0, 0 };
	QcomGlinkFifo tx = { &head, &tail, fifo, FIFO_BYTES };
	QcomGlinkFifo rx = { &head, &tail, fifo, FIFO_BYTES };
	qcom_glink_init(&g, tx, rx, NULL, NULL);
	head = 8;
	assert(qcom_glink_poll(&g) == QcomGlinkCorrupt && g.broken);
	assert(qcom_glink_poll(&g) == QcomGlinkCorrupt);
}

static void
witness(const char *line, int size)
{
	assert(size > 0 && size < 128);
	assert((size_t)size == strlen(line));
	assert(strstr(line, "codec=1 hardware=0\n"));
}

int
main(void)
{
	test_transport();
	test_corrupt();
	qcom_glink_witness(witness);
	qcom_glink_witness(NULL);
	printf("PASS: strict GLINK host tests kicks=%u/%u\n", kicks_a, kicks_b);
	return 0;
}
