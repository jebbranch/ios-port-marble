/* Host test of the RAMDisk (MARBLEFW1) Wi-Fi firmware provider linked into XNU. */
#include <stdint.h>
#include "marble_wifi_firmware.h"
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct fw_hdr {
	char magic[8];
	uint32_t version;
	uint32_t count;
	uint32_t entries_off;
	uint32_t reserved;
};

struct fw_entry {
	char name[32];
	uint32_t off;
	uint32_t size;
};

static uint8_t *
build_test_blob(size_t *out_size)
{
	static const struct {
		const char *name;
		size_t size;
		uint8_t fill;
	} items[] = {
		{"adsp2.mdt", 64, 0xaa},
		{"amss.bin", 4988928, 0x11},
		{"board-2.bin", 7237392, 0x22},
		{"m3.bin", 266684, 0x33},
		{"regdb.bin", 24310, 0x44},
		{"gmu_gen70000.bin", 32, 0x55},
		{"a730_sqe.fw", 48, 0x66},
		{"a730_zap.mbn", 64, 0x77},
	};
	size_t count = sizeof(items) / sizeof(items[0]);
	size_t entries_off = sizeof(struct fw_hdr);
	size_t data_off = (entries_off + count * sizeof(struct fw_entry) + 3u) & ~3u;
	size_t total = data_off;
	for (size_t i = 0; i < count; ++i) {
		total = ((total + 3u) & ~3u) + items[i].size;
	}
	uint8_t *blob = calloc(1, total);
	assert(blob);
	struct fw_hdr hdr = {{'M','A','R','B','L','E','F','W'}, 1, (uint32_t)count, (uint32_t)entries_off, 0};
	memcpy(blob, &hdr, sizeof(hdr));
	size_t cursor = data_off;
	for (size_t i = 0; i < count; ++i) {
		cursor = (cursor + 3u) & ~3u;
		struct fw_entry ent;
		memset(&ent, 0, sizeof(ent));
		memcpy(ent.name, items[i].name, strlen(items[i].name));
		ent.off = (uint32_t)cursor;
		ent.size = (uint32_t)items[i].size;
		memcpy(blob + entries_off + i * sizeof(ent), &ent, sizeof(ent));
		memset(blob + cursor, items[i].fill, items[i].size);
		cursor += items[i].size;
	}
	*out_size = total;
	return blob;
}

int
main(void)
{
	static const struct {
		const char *path;
		size_t size;
		uint8_t fill;
	} expected[] = {
		{"ath11k/WCN6855/hw2.1/amss.bin", 4988928, 0x11},
		{"ath11k/WCN6855/hw2.1/board-2.bin", 7237392, 0x22},
		{"m3.bin", 266684, 0x33},
		{"regdb.bin", 24310, 0x44},
		{"gmu_gen70000.bin", 32, 0x55},
		{"a730_sqe.fw", 48, 0x66},
		{"a730_zap.mbn", 64, 0x77},
	};
	size_t blob_size = 0;
	uint8_t *blob = build_test_blob(&blob_size);
	marble_wifi_firmware_set_blob(blob, blob_size);

	const uint8_t *bytes = NULL;
	size_t size = 0, total = 0;
	for (size_t i = 0; i < sizeof(expected) / sizeof(expected[0]); ++i) {
		assert(marble_wifi_firmware_get(expected[i].path, &bytes, &size) == 0);
		assert(bytes && size == expected[i].size);
		assert(bytes[0] == expected[i].fill && bytes[size - 1] == expected[i].fill);
		const uint8_t *again = NULL;
		size_t again_size = 0;
		assert(marble_wifi_firmware_get(expected[i].path, &again, &again_size) == 0);
		assert(again == bytes && again_size == size);
		total += size;
	}
	assert(marble_wifi_firmware_inventory() == total);
	struct marble_wifi_fw_diag diag;
	marble_wifi_firmware_diag(&diag);
	assert(diag.mode == MARBLE_WIFI_FW_MODE_AUTO);
	assert(diag.step == 10u && diag.scan_err == 0 && diag.last_rc == 0);
	assert(diag.blob_size == blob_size && diag.count == 8u);
	assert(memcmp(&diag.magic0, "MARB", 4) == 0 && memcmp(&diag.magic1, "LEFW", 4) == 0);

	for (unsigned m = 0; m <= MARBLE_WIFI_FW_MODE_AUTO + 2u; ++m) {
		marble_wifi_firmware_set_mode(m);
		assert(marble_wifi_firmware_inventory() == total);
		assert(marble_wifi_firmware_get("m3.bin", &bytes, &size) == 0 && size == 266684);
		marble_wifi_firmware_diag(&diag);
		assert(diag.mode == (m <= MARBLE_WIFI_FW_MODE_AUTO ? m : MARBLE_WIFI_FW_MODE_AUTO));
		assert(diag.step == 10u && diag.scan_err == 0 && diag.last_rc == 0);
	}

	assert(marble_wifi_firmware_get("firmware-2.bin", &bytes, &size) == -ENOENT);
	marble_wifi_firmware_diag(&diag);
	assert(diag.last_rc == -ENOENT);
	assert(bytes == NULL && size == 0);
	assert(marble_wifi_firmware_get(NULL, &bytes, &size) == -EINVAL);
	assert(marble_wifi_firmware_get("m3.bin", NULL, &size) == -EINVAL);
	assert(marble_wifi_firmware_get("m3.bin", &bytes, NULL) == -EINVAL);
	free(blob);
	puts("PASS: MARBLEFW1 RAMDisk Wi-Fi firmware provider, modes, diag, borrowed storage and API-1 fallback");
	return 0;
}
