/* Synthetic-only SMEM/SMP2P codec tests. No MMIO, IPCC, modem or firmware. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "marble_qcom_ipc.h"

enum {
	SMEM_BYTES = 0x4000,
	PART_OFFSET = 0x100,
	PART_BYTES = 0x1000,
	TOC_OFFSET = SMEM_BYTES - 0x1000,
};

static void
put32(uint8_t *p, uint32_t at, uint32_t value)
{
	p[at] = (uint8_t)value;
	p[at + 1] = (uint8_t)(value >> 8);
	p[at + 2] = (uint8_t)(value >> 16);
	p[at + 3] = (uint8_t)(value >> 24);
}

static uint32_t
get32(const uint8_t *p, uint32_t at)
{
	return (uint32_t)p[at] | (uint32_t)p[at + 1] << 8 |
	    (uint32_t)p[at + 2] << 16 | (uint32_t)p[at + 3] << 24;
}

static void
make_smem(uint8_t *bytes)
{
	memset(bytes, 0, SMEM_BYTES);
	put32(bytes, TOC_OFFSET, 0x434f5424u);
	put32(bytes, TOC_OFFSET + 4, 1);
	put32(bytes, TOC_OFFSET + 8, 1);
	put32(bytes, TOC_OFFSET + 32, PART_OFFSET);
	put32(bytes, TOC_OFFSET + 36, PART_BYTES);
	put32(bytes, TOC_OFFSET + 44, MARBLE_SMEM_HOST_APPS |
	    (uint32_t)MARBLE_SMEM_HOST_GLOBAL << 16);
	put32(bytes, TOC_OFFSET + 48, 0x20);
	put32(bytes, PART_OFFSET, 0x54525024u);
	put32(bytes, PART_OFFSET + 4, MARBLE_SMEM_HOST_APPS |
	    (uint32_t)MARBLE_SMEM_HOST_GLOBAL << 16);
	put32(bytes, PART_OFFSET + 8, PART_BYTES);
	put32(bytes, PART_OFFSET + 12, 32);
	put32(bytes, PART_OFFSET + 16, PART_BYTES);
}

static void
test_smem(void)
{
	uint8_t bytes[SMEM_BYTES];
	make_smem(bytes);
	marble_smem_t smem = { bytes, sizeof(bytes) };
	marble_smem_partition_t part;
	assert(marble_smem_partition(&smem, MARBLE_SMEM_HOST_APPS,
	    MARBLE_SMEM_HOST_GLOBAL, &part) == MARBLE_SMEM_OK);
	assert(part.offset == PART_OFFSET && part.size == PART_BYTES);
	assert(marble_smem_partition(&smem, 1, 2, &part) ==
	    MARBLE_SMEM_NO_PARTITION);
	assert(marble_smem_partition(&smem, 0, 0, NULL) ==
	    MARBLE_SMEM_NO_TABLE);
	assert(marble_smem_read32(NULL, 0) == 0);
	assert(marble_smem_read32(&smem, 1) == 0);
	marble_smem_write32(&smem, 1, 0xdeadbeef);
	assert(get32(bytes, 1) == 0);

	uint32_t offset = 0, size = 0;
	assert(marble_smem_find(&smem, &part, 0x123, &offset, &size) ==
	    MARBLE_SMEM_MISSING);
	assert(marble_smem_alloc(&smem, &part, 0x123, 13) == MARBLE_SMEM_OK);
	assert(marble_smem_find(&smem, &part, 0x123, &offset, &size) ==
	    MARBLE_SMEM_OK);
	assert(offset == PART_OFFSET + 32 + 16 && size == 13);
	for (unsigned i = 0; i < 16; i++) {
		assert(bytes[offset + i] == 0);
	}
	assert(marble_smem_alloc(&smem, &part, 0x123, 13) ==
	    MARBLE_SMEM_EXISTS);
	assert(marble_smem_alloc(&smem, &part, 0x124, UINT32_MAX) ==
	    MARBLE_SMEM_NO_SPACE);

	put32(bytes, PART_OFFSET + 32 + 8, 0xffff0000u);
	assert(marble_smem_find(&smem, &part, 0x123, &offset, &size) ==
	    MARBLE_SMEM_CORRUPT);
	make_smem(bytes);
	assert(marble_smem_partition(&smem, 0, MARBLE_SMEM_HOST_GLOBAL, &part) ==
	    MARBLE_SMEM_OK);
	put32(bytes, PART_OFFSET + 32, 0xa50000ffu);
	put32(bytes, PART_OFFSET + 12, 48);
	int corrupt_rc = marble_smem_find(&smem, &part, 0x123, &offset, &size);
	if (corrupt_rc != MARBLE_SMEM_CORRUPT) {
		fprintf(stderr, "unexpected SMEM corrupt rc=%d offset=%u size=%u\n",
		    corrupt_rc, offset, size);
	}
	assert(corrupt_rc == MARBLE_SMEM_CORRUPT);
	make_smem(bytes);
	put32(bytes, TOC_OFFSET + 36, 0xffffffffu);
	assert(marble_smem_partition(&smem, 0, MARBLE_SMEM_HOST_GLOBAL, &part) ==
	    MARBLE_SMEM_BAD_PARTITION);
	puts("PASS: SMEM TOC/partition, uncached allocation, alignment, overflow and corruption");
}

static void
test_smp2p(void)
{
	volatile uint32_t out[MARBLE_SMP2P_ITEM_BYTES / 4];
	volatile uint32_t in[MARBLE_SMP2P_ITEM_BYTES / 4];
	marble_smp2p_t local, remote;
	marble_smp2p_init_out(&local, out, 0, 1);
	marble_smp2p_init_out(&remote, in, 1, 0);
	assert(out[0] == MARBLE_SMP2P_MAGIC);
	assert((out[1] & 0xff) == MARBLE_SMP2P_VERSION);
	assert(marble_smp2p_add_entry(&local, "MODEM") == 0);
	assert(marble_smp2p_add_entry(&local, "MODEM") == 1);
	assert(marble_smp2p_update(&local, 0, 1, 1) == 1);
	assert(marble_smp2p_update(&local, 0, 1, 1) == 0);
	assert(marble_smp2p_out_value(&local, 0) == 1);
	assert(marble_smp2p_update(&local, -1, 1, 1) == -1);
	assert(marble_smp2p_update(&local, 15, 1, 1) == -1);
	assert(marble_smp2p_add_entry(&local, "12345678901234567") == -1);
	assert(marble_smp2p_add_entry(&local, NULL) == -1);

	assert(marble_smp2p_add_entry(&remote, "MODEM") == 0);
	remote.out[5 + 4] = 0x5;
	remote.out[4] = MARBLE_SMP2P_FLAG_RESTART_DONE;
	local.in = in;
	assert(marble_smp2p_check_in(local.in, 0, 1) == 0);
	uint32_t value = 0, changed = 0;
	assert(marble_smp2p_service(&local, "MODEM", &value, &changed) == 1);
	assert(value == 5 && changed == 5);
	assert((out[4] & MARBLE_SMP2P_FLAG_RESTART_ACK) != 0);
	assert(marble_smp2p_service(&local, "MODEM", &value, &changed) == 0);
	assert(value == 5 && changed == 0);
	assert(marble_smp2p_find_in(&local, "NOPE") == -1);
	assert(marble_smp2p_in_value(&local, -1) == 0);
	assert(marble_smp2p_out_value(&local, 16) == 0);
	assert(marble_smp2p_service(&local, NULL, NULL, &changed) == 0);

	in[0] = 0;
	assert(marble_smp2p_check_in(in, 0, 1) == -1);
	in[0] = MARBLE_SMP2P_MAGIC;
	in[1] = 2;
	assert(marble_smp2p_check_in(in, 0, 1) == -2);
	in[1] = MARBLE_SMP2P_VERSION;
	in[2] = 0;
	assert(marble_smp2p_check_in(in, 0, 1) == -3);
	in[2] = 1;
	in[3] = 17;
	assert(marble_smp2p_check_in(in, 0, 1) == -4);
	marble_smp2p_init_out(NULL, out, 0, 1);
	marble_smp2p_init_out(&local, NULL, 0, 1);
	assert(marble_smp2p_update(&local, 0, 1, 1) == -1);
	puts("PASS: SMP2P names, counts, bit updates, feature/SSR ack, malformed headers and indices");
}

static void
emit_witness(const char *line, int size)
{
	assert(size > 0 && size < 128);
	assert((size_t)size == strlen(line));
	assert(strstr(line, "smem=1 smp2p=1 hardware=0\n"));
}

int
main(void)
{
	test_smem();
	test_smp2p();
	marble_qcom_ipc_witness(emit_witness);
	marble_qcom_ipc_witness(NULL);
	return 0;
}
