#ifndef SWEET_WIFI_FIRMWARE_H
#define SWEET_WIFI_FIRMWARE_H

#include <stddef.h>
#include <stdint.h>

enum {
	SWEET_WIFI_FW_MODE_WCOMB_DATA = 0,
	SWEET_WIFI_FW_MODE_IO_DATA = 1,
	SWEET_WIFI_FW_MODE_IO_CONTIG = 2,
	SWEET_WIFI_FW_MODE_AUTO = 3,
};

struct sweet_wifi_fw_diag {
	uint32_t mode;
	uint32_t step;
	int32_t dt_rc;
	int32_t prop_rc;
	uint32_t prop_len;
	uint32_t wimg_used;
	uint64_t blob_pa;
	uint64_t blob_size;
	uint32_t magic0;
	uint32_t magic1;
	uint32_t version;
	uint32_t count;
	uint32_t entries_off;
	int32_t scan_err;
	int32_t last_rc;
	uint32_t alloc_contig;
};

size_t sweet_wifi_firmware_inventory(void);
int sweet_wifi_firmware_get(const char *path, const uint8_t **data, size_t *size);
void sweet_wifi_firmware_set_blob(const void *blob, size_t size);
void sweet_wifi_firmware_set_mode(unsigned mode);
void sweet_wifi_firmware_diag(struct sweet_wifi_fw_diag *out);

#endif
