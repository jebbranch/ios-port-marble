/* Firmware provider for the marble board adapter via local RAMDisk (MARBLEFW1).
 * Keeps proprietary WCN6855 blobs out of the linked XNU kernel binary. */
#include <stdint.h>
#include "marble_wifi_firmware.h"
#include <errno.h>
#include <string.h>

extern int SecureDTLookupEntry(const void *, const char *, void **);
extern int SecureDTGetProperty(const void *, const char *, const void **, unsigned int *);
extern uintptr_t ml_io_map_unmappable(uintptr_t, size_t, unsigned);
extern void ml_io_unmap(uintptr_t, size_t);
extern void *IOMallocData(size_t);
extern void IOFreeData(void *, size_t);
extern void *IOMallocContiguous(size_t, size_t, uintptr_t *);
extern void IOFreeContiguous(void *, size_t);

#define XNU_PAGE 0x4000u
#define XNU_DT_SUCCESS 1
#define XNU_VM_WIMG_WCOMB 0x6u
#define XNU_VM_WIMG_IO 0x7u
#define FW_BLOB_MAX_ENTRIES 64u

struct marble_fw_hdr {
	char magic[8];
	uint32_t version;
	uint32_t count;
	uint32_t entries_off;
	uint32_t reserved;
};

struct marble_fw_entry {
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
	int contig;
};

static struct fw_slot files[] = {
	{"amss.bin", 0, 0, NULL, 0, 0},
	{"board-2.bin", 0, 0, NULL, 0, 0},
	{"m3.bin", 0, 0, NULL, 0, 0},
	{"regdb.bin", 0, 0, NULL, 0, 0},
	/* GMU and CP microcode for the opt-in Adreno path (marblegpu=2). */
	{"gmu_gen70000.bin", 0, 0, NULL, 0, 0},
	{"a730_sqe.fw", 0, 0, NULL, 0, 0},
	{"a730_zap.mbn", 0, 0, NULL, 0, 0},
};

static struct {
	const uint8_t *host_blob;
	size_t host_size;
	uint64_t blob_pa;
	uint64_t blob_size;
	unsigned mode;
	unsigned wimg_used;
	unsigned step;
	int dt_rc;
	int prop_rc;
	unsigned prop_len;
	uint32_t magic0;
	uint32_t magic1;
	uint32_t version;
	uint32_t count;
	uint32_t entries_off;
	int scanned;
	int scan_err;
	int last_rc;
	unsigned alloc_contig;
} fw_state = {
	.mode = MARBLE_WIFI_FW_MODE_AUTO,
};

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
copy_from_phys_wimg(uint64_t pa, void *dst, size_t len, unsigned wimg)
{
	uint64_t base_pa = pa & ~(uint64_t)(XNU_PAGE - 1u);
	size_t page_off = (size_t)(pa - base_pa);
	if (len > SIZE_MAX - page_off - (XNU_PAGE - 1u)) {
		return -EINVAL;
	}
	size_t span = (page_off + len + (XNU_PAGE - 1u)) & ~(size_t)(XNU_PAGE - 1u);
	uintptr_t va = ml_io_map_unmappable((uintptr_t)base_pa, span, wimg);
	if (!va) {
		return -ENOMEM;
	}
	fw_state.wimg_used = wimg;
	read_unaligned_bytes(dst, va + page_off, len);
	ml_io_unmap(va, span);
	return 0;
}

static unsigned
mode_initial_wimg(void)
{
	return (fw_state.mode == MARBLE_WIFI_FW_MODE_IO_DATA ||
	    fw_state.mode == MARBLE_WIFI_FW_MODE_IO_CONTIG) ?
	    XNU_VM_WIMG_IO : XNU_VM_WIMG_WCOMB;
}

static void
reset_slots(void)
{
	for (size_t i = 0; i < sizeof(files) / sizeof(files[0]); ++i) {
		if (!fw_state.host_blob && files[i].data) {
			if (files[i].contig) {
				IOFreeContiguous((void *)files[i].data, files[i].size);
			} else {
				IOFreeData((void *)files[i].data, files[i].size);
			}
		}
		files[i].off = 0;
		files[i].size = 0;
		files[i].data = NULL;
		files[i].present = 0;
		files[i].contig = 0;
	}
}

void
marble_wifi_firmware_set_blob(const void *blob, size_t size)
{
	reset_slots();
	fw_state.host_blob = (const uint8_t *)blob;
	fw_state.host_size = size;
	fw_state.blob_pa = 0;
	fw_state.blob_size = 0;
	fw_state.wimg_used = 0;
	fw_state.step = 0;
	fw_state.dt_rc = 0;
	fw_state.prop_rc = 0;
	fw_state.prop_len = 0;
	fw_state.magic0 = 0;
	fw_state.magic1 = 0;
	fw_state.version = 0;
	fw_state.count = 0;
	fw_state.entries_off = 0;
	fw_state.scanned = 0;
	fw_state.scan_err = 0;
	fw_state.last_rc = 0;
	fw_state.alloc_contig = 0;
}

void
marble_wifi_firmware_set_mode(unsigned mode)
{
	reset_slots();
	fw_state.mode = mode <= MARBLE_WIFI_FW_MODE_AUTO ? mode : MARBLE_WIFI_FW_MODE_AUTO;
	fw_state.wimg_used = 0;
	fw_state.step = 0;
	fw_state.scanned = 0;
	fw_state.scan_err = 0;
	fw_state.last_rc = 0;
	fw_state.alloc_contig = 0;
}

void
marble_wifi_firmware_diag(struct marble_wifi_fw_diag *out)
{
	if (!out) return;
	out->mode = fw_state.mode;
	out->step = fw_state.step;
	out->dt_rc = (int32_t)fw_state.dt_rc;
	out->prop_rc = (int32_t)fw_state.prop_rc;
	out->prop_len = fw_state.prop_len;
	out->wimg_used = fw_state.wimg_used;
	out->blob_pa = fw_state.blob_pa;
	out->blob_size = fw_state.blob_size;
	out->magic0 = fw_state.magic0;
	out->magic1 = fw_state.magic1;
	out->version = fw_state.version;
	out->count = fw_state.count;
	out->entries_off = fw_state.entries_off;
	out->scan_err = (int32_t)fw_state.scan_err;
	out->last_rc = (int32_t)fw_state.last_rc;
	out->alloc_contig = fw_state.alloc_contig;
}

static int
hdr_valid(const struct marble_fw_hdr *hdr, uint64_t blob_size)
{
	return memcmp(hdr->magic, "MARBLEFW1", 8) == 0 && hdr->version == 1u &&
	    hdr->count > 0 && hdr->count <= FW_BLOB_MAX_ENTRIES &&
	    hdr->entries_off <= 0x4000u &&
	    (uint64_t)hdr->entries_off +
	    (uint64_t)hdr->count * sizeof(struct marble_fw_entry) <= blob_size;
}

static void
record_hdr(const struct marble_fw_hdr *hdr)
{
	memcpy(&fw_state.magic0, hdr->magic, 4);
	memcpy(&fw_state.magic1, hdr->magic + 4, 4);
	fw_state.version = hdr->version;
	fw_state.count = hdr->count;
	fw_state.entries_off = hdr->entries_off;
}

static int
scan_blob(void)
{
	struct marble_fw_hdr hdr;
	struct marble_fw_entry entries[FW_BLOB_MAX_ENTRIES];
	uint64_t blob_size = 0;
	unsigned wimg = mode_initial_wimg();
	int err = 0;

	if (fw_state.scanned) {
		return fw_state.scan_err;
	}
	fw_state.scanned = 1;
	memset(&hdr, 0, sizeof(hdr));

	if (fw_state.host_blob) {
		fw_state.step = 3u;
		if (fw_state.host_size < sizeof(hdr)) {
			fw_state.scan_err = -ENOENT;
			fw_state.last_rc = fw_state.scan_err;
			return fw_state.scan_err;
		}
		memcpy(&hdr, fw_state.host_blob, sizeof(hdr));
		blob_size = fw_state.host_size;
		fw_state.blob_size = blob_size;
	} else {
		void *mmap_entry = NULL;
		const void *prop = NULL;
		unsigned int prop_len = 0;
		fw_state.step = 1u;
		fw_state.dt_rc = SecureDTLookupEntry(NULL, "/chosen/memory-map", &mmap_entry);
		if (fw_state.dt_rc != XNU_DT_SUCCESS || !mmap_entry) {
			fw_state.scan_err = -ENOENT;
			fw_state.last_rc = fw_state.scan_err;
			return fw_state.scan_err;
		}
		fw_state.step = 2u;
		fw_state.prop_rc = SecureDTGetProperty(mmap_entry, "RAMDisk", &prop, &prop_len);
		fw_state.prop_len = prop_len;
		if (fw_state.prop_rc != XNU_DT_SUCCESS || prop_len < 16u || !prop) {
			fw_state.scan_err = -ENOENT;
			fw_state.last_rc = fw_state.scan_err;
			return fw_state.scan_err;
		}
		fw_state.step = 3u;
		memcpy(&fw_state.blob_pa, prop, sizeof(uint64_t));
		memcpy(&fw_state.blob_size, (const uint8_t *)prop + sizeof(uint64_t), sizeof(uint64_t));
		blob_size = fw_state.blob_size;
		if (!fw_state.blob_pa || blob_size < sizeof(hdr)) {
			fw_state.scan_err = -ENOENT;
			fw_state.last_rc = fw_state.scan_err;
			return fw_state.scan_err;
		}
		fw_state.step = 4u;
		err = copy_from_phys_wimg(fw_state.blob_pa, &hdr, sizeof(hdr), wimg);
		if ((err || !hdr_valid(&hdr, blob_size)) &&
		    fw_state.mode == MARBLE_WIFI_FW_MODE_AUTO &&
		    wimg != XNU_VM_WIMG_IO) {
			wimg = XNU_VM_WIMG_IO;
			err = copy_from_phys_wimg(fw_state.blob_pa, &hdr, sizeof(hdr), wimg);
		}
		if (err) {
			fw_state.scan_err = err;
			fw_state.last_rc = err;
			return err;
		}
	}

	record_hdr(&hdr);
	if (!hdr_valid(&hdr, blob_size)) {
		fw_state.step = 5u;
		fw_state.scan_err = -EIO;
		fw_state.last_rc = fw_state.scan_err;
		return fw_state.scan_err;
	}

	size_t table_bytes = (size_t)hdr.count * sizeof(entries[0]);
	if (fw_state.host_blob) {
		memcpy(entries, fw_state.host_blob + hdr.entries_off, table_bytes);
	} else {
		fw_state.step = 6u;
		err = copy_from_phys_wimg(fw_state.blob_pa + hdr.entries_off,
		    entries, table_bytes, fw_state.wimg_used ? fw_state.wimg_used : wimg);
		if (err) {
			fw_state.scan_err = err;
			fw_state.last_rc = err;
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
	fw_state.step = 7u;
	fw_state.scan_err = 0;
	fw_state.last_rc = 0;
	return 0;
}

/* Run locally or on device before handing these bytes to the transport. */
size_t
marble_wifi_firmware_inventory(void)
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

static void *
alloc_slot_buf(size_t size, int *out_contig)
{
	void *buf = NULL;
	*out_contig = 0;
	if (fw_state.mode != MARBLE_WIFI_FW_MODE_IO_CONTIG) {
		buf = IOMallocData(size);
		if (buf) return buf;
		if (fw_state.mode != MARBLE_WIFI_FW_MODE_AUTO) return NULL;
	}
	buf = IOMallocContiguous(size, XNU_PAGE, NULL);
	if (buf) {
		*out_contig = 1;
		fw_state.alloc_contig = 1u;
	}
	return buf;
}

static void
free_slot_buf(void *buf, size_t size, int contig)
{
	if (!buf) return;
	if (contig) {
		IOFreeContiguous(buf, size);
	} else {
		IOFreeData(buf, size);
	}
}

int
marble_wifi_firmware_get(const char *path, const uint8_t **data, size_t *size)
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
		fw_state.last_rc = -EINVAL;
		return -EINVAL;
	}
	err = scan_blob();
	if (err) {
		fw_state.last_rc = err;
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
				fw_state.last_rc = -ENOENT;
				return -ENOENT;
			}
			if (!files[i].data) {
				int contig = 0;
				unsigned wimg = fw_state.wimg_used ?
				    fw_state.wimg_used : mode_initial_wimg();
				void *buf = alloc_slot_buf(files[i].size, &contig);
				if (!buf) {
					fw_state.step = 8u;
					fw_state.last_rc = -ENOMEM;
					return -ENOMEM;
				}
				err = copy_from_phys_wimg(fw_state.blob_pa + files[i].off,
				    buf, files[i].size, wimg);
				if (err && fw_state.mode == MARBLE_WIFI_FW_MODE_AUTO &&
				    wimg != XNU_VM_WIMG_IO) {
					err = copy_from_phys_wimg(fw_state.blob_pa + files[i].off,
					    buf, files[i].size, XNU_VM_WIMG_IO);
				}
				if (err) {
					fw_state.step = 9u;
					fw_state.last_rc = err;
					free_slot_buf(buf, files[i].size, contig);
					return err;
				}
				files[i].contig = contig;
				files[i].data = (const uint8_t *)buf;
			}
			fw_state.step = 10u;
			fw_state.last_rc = 0;
			*data = files[i].data;
			*size = files[i].size;
			return 0;
		}
	}
	/* No firmware-2.bin: ath11k intentionally falls back to API 1.
	 * The board worker, not this table, supplies wlan_mac.bin. */
	fw_state.last_rc = -ENOENT;
	return -ENOENT;
}
