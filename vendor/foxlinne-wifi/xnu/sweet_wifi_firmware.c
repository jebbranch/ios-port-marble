/* Firmware provider for the marble board adapter via local RAMDisk (SWEETFW1).
 * Keeps proprietary WCN6855 blobs out of the linked XNU kernel binary. */
#include <stdint.h>
#include "sweet_wifi_firmware.h"
#include <errno.h>
#include <string.h>

extern int SecureDTLookupEntry(const void *, const char *, void **);
extern int SecureDTGetProperty(const void *, const char *, const void **, unsigned int *);
extern uintptr_t ml_io_map_unmappable(uintptr_t, size_t, unsigned);
extern void ml_io_unmap(uintptr_t, size_t);
extern void *IOMallocData(size_t);
extern void IOFreeData(void *, size_t);

#define XNU_PAGE 0x4000u
#define XNU_VM_WIMG_WCOMB 0x6u
#define FW_BLOB_MAX_ENTRIES 64u

struct sweet_fw_hdr {
	char magic[8];
	uint32_t version;
	uint32_t count;
	uint32_t entries_off;
	uint32_t reserved;
};

struct sweet_fw_entry {
	char name[32];
	uint32_t off;
	uint32_t size;
};

struct fw_slot {
	const char *name;
	uint32_t off;
	uint32_t size;
	const uint8_t *data;
	int present;
};

static struct fw_slot files[] = {
	{"amss.bin", 0, 0, NULL, 0},
	{"board-2.bin", 0, 0, NULL, 0},
	{"m3.bin", 0, 0, NULL, 0},
	{"regdb.bin", 0, 0, NULL, 0},
};

static struct {
	const uint8_t *host_blob;
	size_t host_size;
	uint64_t blob_pa;
	uint64_t blob_size;
	int scanned;
	int scan_err;
} fw_state;

static void
read_unaligned_bytes(void *dst, uintptr_t src, size_t len)
{
	uint8_t *d = (uint8_t *)dst;
	const volatile uint8_t *s = (const volatile uint8_t *)src;
	for (size_t i = 0; i < len; ++i) {
		d[i] = s[i];
	}
}

static int
copy_from_phys(uint64_t pa, void *dst, size_t len)
{
	uint64_t base_pa = pa & ~(uint64_t)(XNU_PAGE - 1u);
	size_t page_off = (size_t)(pa - base_pa);
	if (len > SIZE_MAX - page_off - (XNU_PAGE - 1u)) {
		return -EINVAL;
	}
	size_t span = (page_off + len + (XNU_PAGE - 1u)) & ~(size_t)(XNU_PAGE - 1u);
	uintptr_t va = ml_io_map_unmappable((uintptr_t)base_pa, span, XNU_VM_WIMG_WCOMB);
	if (!va) {
		return -ENOMEM;
	}
	read_unaligned_bytes(dst, va + page_off, len);
	ml_io_unmap(va, span);
	return 0;
}

static void
reset_slots(void)
{
	for (size_t i = 0; i < sizeof(files) / sizeof(files[0]); ++i) {
		if (!fw_state.host_blob && files[i].data) {
			IOFreeData((void *)files[i].data, files[i].size);
		}
		files[i].off = 0;
		files[i].size = 0;
		files[i].data = NULL;
		files[i].present = 0;
	}
}

void
sweet_wifi_firmware_set_blob(const void *blob, size_t size)
{
	reset_slots();
	fw_state.host_blob = (const uint8_t *)blob;
	fw_state.host_size = size;
	fw_state.blob_pa = 0;
	fw_state.blob_size = 0;
	fw_state.scanned = 0;
	fw_state.scan_err = 0;
}

static int
scan_blob(void)
{
	struct sweet_fw_hdr hdr;
	struct sweet_fw_entry entries[FW_BLOB_MAX_ENTRIES];
	uint64_t blob_size = 0;
	int err = 0;

	if (fw_state.scanned) {
		return fw_state.scan_err;
	}
	fw_state.scanned = 1;

	if (fw_state.host_blob) {
		if (fw_state.host_size < sizeof(hdr)) {
			fw_state.scan_err = -ENOENT;
			return fw_state.scan_err;
		}
		memcpy(&hdr, fw_state.host_blob, sizeof(hdr));
		blob_size = fw_state.host_size;
	} else {
		void *mmap_entry = NULL;
		const void *prop = NULL;
		unsigned int prop_len = 0;
		if (SecureDTLookupEntry(NULL, "/chosen/memory-map", &mmap_entry) != 0 ||
		    SecureDTGetProperty(mmap_entry, "RAMDisk", &prop, &prop_len) != 0 ||
		    prop_len < 16u || !prop) {
			fw_state.scan_err = -ENOENT;
			return fw_state.scan_err;
		}
		memcpy(&fw_state.blob_pa, prop, sizeof(uint64_t));
		memcpy(&fw_state.blob_size, (const uint8_t *)prop + sizeof(uint64_t), sizeof(uint64_t));
		blob_size = fw_state.blob_size;
		if (!fw_state.blob_pa || blob_size < sizeof(hdr)) {
			fw_state.scan_err = -ENOENT;
			return fw_state.scan_err;
		}
		err = copy_from_phys(fw_state.blob_pa, &hdr, sizeof(hdr));
		if (err) {
			fw_state.scan_err = err;
			return err;
		}
	}

	if (memcmp(hdr.magic, "SWEETFW1", 8) != 0 || hdr.version != 1u ||
	    hdr.count == 0 || hdr.count > FW_BLOB_MAX_ENTRIES ||
	    hdr.entries_off > 0x4000u ||
	    (uint64_t)hdr.entries_off + (uint64_t)hdr.count * sizeof(entries[0]) > blob_size) {
		fw_state.scan_err = -EIO;
		return fw_state.scan_err;
	}

	size_t table_bytes = (size_t)hdr.count * sizeof(entries[0]);
	if (fw_state.host_blob) {
		memcpy(entries, fw_state.host_blob + hdr.entries_off, table_bytes);
	} else {
		err = copy_from_phys(fw_state.blob_pa + hdr.entries_off, entries, table_bytes);
		if (err) {
			fw_state.scan_err = err;
			return err;
		}
	}

	for (uint32_t i = 0; i < hdr.count; ++i) {
		char ename[33];
		memcpy(ename, entries[i].name, 32);
		ename[32] = '\0';
		if (!entries[i].size || (uint64_t)entries[i].off > blob_size ||
		    (uint64_t)entries[i].size > blob_size - entries[i].off) {
			continue;
		}
		for (size_t j = 0; j < sizeof(files) / sizeof(files[0]); ++j) {
			if (!strcmp(ename, files[j].name)) {
				files[j].off = entries[i].off;
				files[j].size = entries[i].size;
				files[j].present = 1;
				if (fw_state.host_blob) {
					files[j].data = fw_state.host_blob + entries[i].off;
				}
			}
		}
	}
	fw_state.scan_err = 0;
	return 0;
}

/* Run locally or on device before handing these bytes to the transport. */
size_t
sweet_wifi_firmware_inventory(void)
{
	size_t total = 0;
	if (scan_blob()) {
		return 0;
	}
	for (size_t i = 0; i < sizeof(files) / sizeof(files[0]); ++i) {
		if (!files[i].present || files[i].size > SIZE_MAX - total) {
			return 0;
		}
		total += files[i].size;
	}
	return total;
}

int
sweet_wifi_firmware_get(const char *path, const uint8_t **data, size_t *size)
{
	const char *name;
	int err;

	if (data) {
		*data = NULL;
	}
	if (size) {
		*size = 0;
	}
	if (!path || !data || !size) {
		return -EINVAL;
	}
	err = scan_blob();
	if (err) {
		return err;
	}
	name = path;
	for (const char *p = path; *p; ++p) {
		if (*p == '/') {
			name = p + 1;
		}
	}
	for (size_t i = 0; i < sizeof(files) / sizeof(files[0]); ++i) {
		if (!strcmp(name, files[i].name)) {
			if (!files[i].present || !files[i].size) {
				return -ENOENT;
			}
			if (!files[i].data) {
				void *buf = IOMallocData(files[i].size);
				if (!buf) {
					return -ENOMEM;
				}
				err = copy_from_phys(fw_state.blob_pa + files[i].off,
				    buf, files[i].size);
				if (err) {
					IOFreeData(buf, files[i].size);
					return err;
				}
				files[i].data = (const uint8_t *)buf;
			}
			*data = files[i].data;
			*size = files[i].size;
			return 0;
		}
	}
	/* No firmware-2.bin: ath11k intentionally falls back to API 1.
	 * The board worker, not this table, supplies wlan_mac.bin. */
	return -ENOENT;
}
