/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/* Local MARBLE diagnostic adapter for the FoXLinne ath11k board ABI. */
#include "nw_abi.h"
#include "nw_control_endpoint.h"
#include "marble_wifi_dma_arena.h"
#include "marble_wifi_firmware.h"
#include "marble_wifi_net_abi.h"
#include "marble_wifi_pci_guard.h"
#include "marble_wifi_smmu.h"
#include <errno.h>
#include <stdio.h>
#include <string.h>

/* XNU 8796 machine_routines, IOLib, pmap, clock and MARBLELOG interfaces.
 * Keep XNU's headers separate from the imported Linux compatibility headers. */
extern uintptr_t ml_io_map(uintptr_t, size_t);
extern uintptr_t ml_io_map_unmappable(uintptr_t, size_t, unsigned);
extern void ml_io_unmap(uintptr_t, size_t);
extern uint64_t kvtophys(uintptr_t);
extern void flush_dcache64(uint64_t, unsigned, int);
extern void *IOMallocContiguous(size_t, size_t, uintptr_t *);
extern void IOFreeContiguous(void *, size_t);
extern void *IOMallocData(size_t);
extern void IOFreeData(void *, size_t);
extern void IOSleep(unsigned);
extern void IODelay(unsigned);
extern uint64_t mach_absolute_time(void);
extern void absolutetime_to_nanoseconds(uint64_t, uint64_t *);
extern void _disable_preemption(void);
extern void _enable_preemption(void);
extern void marble_log_append(const char *, int);
/* Set by the bundle once the station daemon exists in the root: from then on it
 * owns the control port, which accepts one client only. */
extern int nw_wpa_is_staged(void);
extern void marble_log_sync(void);
extern void panic(const char *, ...) __attribute__((noreturn, format(printf, 1, 2)));

#define SMMU_PA 0x15000000u
#define SMMU_GR_BYTES 0x4000u
#define SMMU_CB_BYTES 4096u
/* Prefer the first eligible bank in this list. Only CB74 has relevant
 * local MMIO precedent; IDR1 and an idle snapshot are not access grants. */
static const unsigned smmu_allowed_banks[] = {74u};
#define SMMU_ALLOWED_COUNT (sizeof(smmu_allowed_banks) / sizeof(smmu_allowed_banks[0]))
_Static_assert(SMMU_ALLOWED_COUNT <= 8, "SMMU grant candidate limit");
#define XNU_PAGE 0x4000u
#define XNU_VM_WIMG_WCOMB 0x6u
#define WIFI_MSI_LO 0x820u
#define WIFI_MSI_HI 0x824u
#define WIFI_MSI_EN 0x828u
#define WIFI_MSI_MASK 0x82cu
#define WIFI_MSI_STATUS 0x830u

static struct {
	uintptr_t cfg, dbi, bar, gr, wc;
	void *tables, *backing;
	uint64_t tables_pa, backing_pa;
	size_t bar_bytes;
	unsigned msi, pcie, active, msi_seen, fw, ee, last_state, state_logs;
	unsigned bhi_initial, bhie_initial, transfer_seen;
	unsigned cb_base, smr_count, candidate_count, msi_mmc;
	unsigned candidates[SMMU_ALLOWED_COUNT];
	uintptr_t contexts[SMMU_ALLOWED_COUNT];
	int cfg_error;
	struct marble_wifi_dma_arena arena;
	struct marble_wifi_dma_extent *extents;
} wifi;

static struct {
	uint32_t fw_mode;
	uint32_t mhi_wait_ms;
	uint32_t drv_level;
} wifi_cfg = {
	.fw_mode = MARBLE_WIFI_FW_MODE_AUTO,
	.mhi_wait_ms = 30000u,
	.drv_level = 4u,
};

_Static_assert(sizeof(struct marble_wifi_bss_info) == sizeof(struct nw_bss_info),
    "marble_wifi_bss_info size mismatch");
_Static_assert(offsetof(struct marble_wifi_bss_info, ie) == offsetof(struct nw_bss_info, ie),
    "marble_wifi_bss_info ie offset mismatch");
_Static_assert(sizeof(struct marble_wifi_status) == sizeof(struct nw_wifi_status),
    "marble_wifi_status size mismatch");
_Static_assert(offsetof(struct marble_wifi_status, mac) == offsetof(struct nw_wifi_status, mac),
    "marble_wifi_status mac offset mismatch");
_Static_assert(MARBLE_NW_STA_UP == NW_STA_UP, "STA_UP enum mismatch");
_Static_assert(MARBLE_NW_RES_OK == NW_RES_OK, "RES_OK enum mismatch");
_Static_assert(MARBLE_NW_CTL_OK == NW_CONTROL_OK, "CTL_OK enum mismatch");
_Static_assert(MARBLE_NW_CTL_INVALID == NW_CONTROL_INVALID, "CTL_INVALID enum mismatch");
_Static_assert(MARBLE_NW_CTL_SEND_CLOSED == NW_CONTROL_SEND_CLOSED,
    "CTL_SEND_CLOSED enum mismatch");

static struct {
	const struct marble_wifi_host_ops *host;
	int enabled;
	uint32_t reside_ms;
} wifi_net_cfg;

static const struct marble_wifi_events *net_host_events;
static struct marble_wifi_ctl_transport ctl_host_transport;
static uint32_t net_last_scans;
static unsigned net_scan_logs;
static int net_started;
static uint64_t self_scan_sess;
static uint64_t self_scan_gen;
static uint64_t self_scan_deadline;
static uint64_t self_scan_retry_at;
static int self_scan_state;
static int self_scan_status;
static int self_scan_done;
static int self_scan_ui_req;
static uint32_t self_scan_seq;
static unsigned self_scan_retries;

/* iOS 16 hands the credential to Apple80211 and expects the interface to own
 * the association, but nothing in this tree answers NW_CONTROL_JOIN_REQUEST
 * until the wpa_supplicant frontier runs. The self-scan session therefore
 * answers it for open (key_mgmt NONE) networks; WPA2 needs the supplicant and
 * is reported unsupported instead of waiting out the caller's 30 s join
 * deadline. */
#define MARBLE_JOIN_IDLE 0
#define MARBLE_JOIN_AUTH_SEND 1
#define MARBLE_JOIN_AUTH_WAIT 2
#define MARBLE_JOIN_ASSOC_SEND 3
#define MARBLE_JOIN_ASSOC_WAIT 4
#define MARBLE_JOIN_PORT_SEND 5
#define MARBLE_JOIN_PORT_WAIT 6
#define MARBLE_JOIN_AUTH_RESULT_WAIT 9
#define MARBLE_JOIN_REPORT 7
#define MARBLE_JOIN_DONE 8
/* One reply wait, and how many times one request is resent before giving up.
 * boot92 showed a single accepted AUTHENTICATE that never produced a reply, so
 * a lost request must not consume the whole join deadline. */
#define MARBLE_JOIN_REPLY_MS 1500u
#define MARBLE_JOIN_TRIES 3u
#define MARBLE_JOIN_TIMEOUT_MS 12000u
/* mac80211 runs its own three auth tries before reporting a timeout. */
#define MARBLE_JOIN_AUTH_RESULT_MS 6000u
/* Let a scan that was already running finish before starting auth. */
#define MARBLE_JOIN_SCAN_WAIT_MS 3000u
/* A UI scan may take the radio back, but not in the first seconds of a join. */
#define MARBLE_JOIN_ABORT_GRACE_MS 4000u

struct self_join_target {
	uint8_t ssid[32];
	uint8_t ssid_len;
	uint8_t bssid[6];
	uint8_t has_bssid;
	uint32_t frequency;
	uint32_t password_len;
};
/* The worker receives JOIN_REQUEST and fills the slot the runtime is not
 * reading; the runtime copies the published slot once, on its own thread. */
static struct self_join_target self_join_target;
static struct self_join_target self_join_stage[2];
static int self_join_stage_index = 1;
static int self_join_consumed = 1;
static int self_join_scanned;
static uint32_t self_join_scans_before;
static int self_join_state;
static int self_join_status;
static uint32_t self_join_seq;
static uint64_t self_join_deadline;
static uint64_t self_join_wait_from;
static unsigned self_join_tries;
static uint32_t self_deauth_seq;
static uint8_t self_deauth_bssid[6];
static uint8_t self_connected_bssid[6];
static int self_deauth_req;
/* Diagnostics written by the worker, read when a join stage times out. */
static int self_join_replies;
static int self_join_last_kind;
static int self_join_last_op;
static int self_join_last_status;
static int self_join_last_seq;
static char last_drv_err[144];

static void
record(const char *stage, unsigned a, unsigned b)
{
	char line[128];
	int n = snprintf(line, sizeof(line), "MARBLE WIFI RUNTIME: %s a=%#x b=%#x\n",
	    stage, a, b);
	if (n > 0 && (size_t)n < sizeof(line)) marble_log_append(line, n);
}

static void
mark(const char *stage, unsigned a, unsigned b)
{
	record(stage, a, b);
	marble_log_sync();
}

static uint32_t
rd(uintptr_t va, unsigned off)
{
	uint32_t value = *(volatile uint32_t *)(va + off);
	__asm__ volatile("dmb oshld" ::: "memory");
	return value;
}

static void
wr(uintptr_t va, unsigned off, uint32_t value)
{
	__asm__ volatile("dmb oshst" ::: "memory");
	*(volatile uint32_t *)(va + off) = value;
	__asm__ volatile("dsb osh" ::: "memory");
}

static uintptr_t
smmu_reg(unsigned off, unsigned width)
{
	if (wifi.gr && width <= SMMU_GR_BYTES && off <= SMMU_GR_BYTES - width)
		return wifi.gr + off;
	for (unsigned i = 0; i < wifi.candidate_count; ++i) {
		unsigned cb = wifi.cb_base + wifi.candidates[i] * SMMU_CB_BYTES;
		if (wifi.contexts[i] && width <= SMMU_CB_BYTES && off >= cb &&
		    off - cb <= SMMU_CB_BYTES - width)
			return wifi.contexts[i] + off - cb;
	}
	return 0;
}

static int
smmu_read(void *arg, uint32_t off, uint32_t *value)
{
	(void)arg;
	uintptr_t addr = smmu_reg(off, 4);
	if (!addr || (off & 3)) return EINVAL;
	*value = rd(addr, 0);
	return 0;
}

static int
smmu_write(void *arg, uint32_t off, uint32_t value)
{
	(void)arg;
	uintptr_t addr = smmu_reg(off, 4);
	if (!addr || (off & 3)) return EINVAL;
	wr(addr, 0, value);
	return 0;
}

static int
smmu_write64(void *arg, uint32_t off, uint64_t value)
{
	(void)arg;
	uintptr_t addr = smmu_reg(off, 8);
	if (!addr || (off & 7)) return EINVAL;
	__asm__ volatile("dmb oshst" ::: "memory");
	*(volatile uint64_t *)addr = value;
	__asm__ volatile("dsb osh" ::: "memory");
	return 0;
}

static int
sync_tables(void *arg)
{
	(void)arg;
	flush_dcache64((uintptr_t)wifi.tables, 8192, 0);
	__asm__ volatile("dsb sy" ::: "memory");
	return 0;
}

static void
smmu_delay(void *arg, unsigned us)
{
	(void)arg;
	IODelay(us);
}

static int
owns(void *arg, unsigned bank, unsigned slot)
{
	(void)arg;
	/* Commit calls here only after ruling out conflicting live routes.
	 * Do not map a context outside the allowlist, even if its ID is valid. */
	if (!wifi.gr || slot >= wifi.smr_count) return 0;
	for (unsigned i = 0; i < wifi.candidate_count; ++i) {
		if (wifi.candidates[i] != bank) continue;
		if (!wifi.contexts[i])
			wifi.contexts[i] = ml_io_map(
			    SMMU_PA + wifi.cb_base + bank * SMMU_CB_BYTES, SMMU_CB_BYTES);
		return wifi.contexts[i] != 0;
	}
	return 0;
}

static int
pci_guard_read_command(void *arg, uint32_t *value)
{
	if (!arg || !value) return EINVAL;
	*value = rd((uintptr_t)arg, 4);
	return 0;
}

static int
pci_guard_write_command16(void *arg, uint16_t value)
{
	if (!arg) return EINVAL;
	__asm__ volatile("dmb oshst" ::: "memory");
	*(volatile uint16_t *)((uintptr_t)arg + 4u) = value;
	__asm__ volatile("dsb osh" ::: "memory");
	return 0;
}

static int
blocked(void *arg)
{
	struct marble_wifi_pci_guard_io guard_io = {
		.arg = (void *)wifi.cfg,
		.read_command = pci_guard_read_command,
		.write_command16 = pci_guard_write_command16,
	};
	uint32_t before, after;
	unsigned action;
	char line[144];
	int error;
	int n;

	(void)arg;
	error = marble_wifi_pci_command_guard(&guard_io, &before, &after,
	    &action);
	n = snprintf(line, sizeof(line),
	    "MARBLE WIFI PCICMD: before=%#x after=%#x action=%u errno=%d\n",
	    before, after, action, error);
	if (n > 0 && (size_t)n < sizeof(line))
		marble_log_append(line, n);
	return error == 0;
}

static int
allows_diagnostic(void *arg)
{
	(void)arg;
	/* The caller has gated this mode and excluded other experimental
	 * apps-SMMU writers. This does not assert that DMA has worked. */
	return wifi.active;
}

static void
smmu_checkpoint(void *arg, unsigned step, unsigned bank, unsigned slot)
{
	(void)arg;
	mark("smmu", step, (bank << 16) | slot);
}

static uint64_t
now_ms(void)
{
	uint64_t ns;
	absolutetime_to_nanoseconds(mach_absolute_time(), &ns);
	return ns / 1000000u;
}

static void *
heap_alloc(size_t size)
{
	if (size > SIZE_MAX - 16) return NULL;
	size_t *p = IOMallocData(size + 16);
	if (!p) return NULL;
	p[0] = size + 16;
	return (unsigned char *)p + 16;
}

static void
heap_free(void *value)
{
	if (value) {
		size_t *p = (void *)((unsigned char *)value - 16);
		IOFreeData(p, p[0]);
	}
}

static void *
dma_alloc(size_t size, uint64_t *bus)
{
	return marble_wifi_dma_arena_alloc(&wifi.arena, size, bus);
}

static void
dma_free(size_t size, void *p, uint64_t bus)
{
	(void)size;
	/* Quarantine every DMA allocation during this short diagnostic.
	 * Driver error unwind must not make any range reusable while the
	 * endpoint's DMA ownership or quiescence is still uncertain. */
	(void)p;
	(void)bus;
}

static uint64_t
dma_map(void *p, size_t size, int direction)
{
	(void)direction;
	return marble_wifi_dma_arena_map(&wifi.arena, p, size);
}

static void
dma_sync(uint64_t bus, size_t size, int direction)
{
	(void)bus;
	(void)size;
	(void)direction;
	__asm__ volatile("dsb sy" ::: "memory");
}

static void
log_fw_diag(const char *tag)
{
	struct marble_wifi_fw_diag d;
	char line[192];
	marble_wifi_firmware_diag(&d);
	int n = snprintf(line, sizeof(line),
	    "MARBLE WIFI FWDIAG: %s m=%u s=%u dt=%d/%d(%u) w=%u pa=%#llx sz=%#llx mg=%08x%08x v=%u c=%u o=%u se=%d rc=%d cg=%u\n",
	    tag, d.mode, d.step, d.dt_rc, d.prop_rc, d.prop_len, d.wimg_used,
	    (unsigned long long)d.blob_pa, (unsigned long long)d.blob_size,
	    d.magic0, d.magic1, d.version, d.count, d.entries_off,
	    d.scan_err, d.last_rc, d.alloc_contig);
	if (n > 0 && (size_t)n < sizeof(line)) {
		marble_log_append(line, n);
		marble_log_sync();
	}
}

static int
firmware(const char *path, const uint8_t **data, size_t *size)
{
	static unsigned fw_fails;
	int rc = marble_wifi_firmware_get(path, data, size);
	if (!rc && wifi.fw++ < 12) {
		record("firmware-borrow", wifi.fw, (unsigned)*size);
	} else if (rc && fw_fails < 12) {
		struct marble_wifi_fw_diag d;
		char line[192];
		++fw_fails;
		marble_wifi_firmware_diag(&d);
		int n = snprintf(line, sizeof(line),
		    "MARBLE WIFI FWFAIL: i=%u rc=%d p=%.48s s=%u se=%d lrc=%d\n",
		    fw_fails, rc, path ? path : "(null)", d.step, d.scan_err, d.last_rc);
		if (n > 0 && (size_t)n < sizeof(line)) {
			marble_log_append(line, n);
			if (fw_fails <= 4) marble_log_sync();
		}
	}
	return rc;
}

static int
cfg_offset(int offset, int width, unsigned *at)
{
	unsigned v = (unsigned)offset;
	if (v & 0x80000000u) {
		v &= 0x7fffffffu;
		if (v > 0x3fu || !wifi.pcie) return -EINVAL;
		v += wifi.pcie;
	}
	if ((width != 1 && width != 2 && width != 4) || v >= 256 ||
	    (v & ((unsigned)width - 1u))) return -EINVAL;
	*at = v;
	return 0;
}

static int
cfg_read(int offset, int width, uint32_t *value)
{
	unsigned at;
	if (!value) return -EINVAL;
	*value = 0;
	if (cfg_offset(offset, width, &at)) return -EINVAL;
	uint32_t word = rd(wifi.cfg, at & ~3u);
	if (word == UINT32_MAX) return -EIO;
	*value = width == 4 ? word :
	    (word >> ((at & 3u) * 8u)) & (width == 2 ? 0xffffu : 0xffu);
	return 0;
}

static int
cfg_write(int offset, int width, uint32_t value)
{
	unsigned at;
	uint32_t got;
	/* Allow only the MSI capability and PCIe Device/Link Control. In
	 * particular the imported stack may not change PCI_COMMAND or BAR. */
	if (cfg_offset(offset, width, &at)) goto fail;
	if (at == wifi.msi && width == 4) {
		at += 2;
		width = 2;
		value >>= 16;
	}
	if (!(width == 2 && (at == wifi.msi + 2 || at == wifi.pcie + 8 ||
	    at == wifi.pcie + 0x10)) &&
	    !(width == 4 && (at == wifi.msi + 4 || at == wifi.msi + 8 ||
	    at == wifi.msi + 12))) goto fail;
	if (width == 4) {
		wr(wifi.cfg, at, value);
	} else {
		/* ARM PCI config is accessed through the existing CFG ATU. A
		 * halfword write avoids echoing W1C Device Status bits. */
		value &= 0xffffu;
		__asm__ volatile("dmb oshst" ::: "memory");
		*(volatile uint16_t *)(wifi.cfg + at) = (uint16_t)value;
		__asm__ volatile("dsb osh" ::: "memory");
	}
	if (cfg_read((int)at, width, &got) || got != value) {
		record("cfg-write-mismatch", (at << 16) | (value & 0xffffu), got);
		goto fail;
	}
	return 0;
fail:
	wifi.cfg_error = EIO;
	return -EIO;
}

static int
msi_target(uint32_t *lo, uint32_t *hi, uint32_t *data)
{
	*lo = MARBLE_WIFI_DMA_IOVA;
	*hi = *data = 0;
	return 0;
}

static void *
reject_phys(uint64_t address, size_t bytes)
{
	(void)address;
	(void)bytes;
	return NULL;
}

static unsigned
boot_window(unsigned off, unsigned last)
{
	uint32_t base = rd(wifi.bar, off);
	return base >= 0x100u && !(base & 3u) &&
	    base <= wifi.bar_bytes - last - 4u ? base : 0;
}

static unsigned
observe_mhi(void)
{
	unsigned bhi = boot_window(0x28u, 0x2cu);
	if (!bhi) return 0;
	unsigned ee = rd(wifi.bar, bhi + 0x28u);
	unsigned status = rd(wifi.bar, bhi + 0x2cu);
	if (ee > 7 || status == UINT32_MAX) return 0;
	if (wifi.ee != ee || wifi.last_state != status) {
		wifi.ee = ee;
		wifi.last_state = status;
		if (wifi.state_logs++ < 12) mark("bhi-state", ee, status);
	}
	return ee == 2u || ee == 4u;
}

static void
observe_transfer(void)
{
	/* BHI and BHIe have different register layouts. Only report a new
	 * nonzero doorbell and a completed transfer from this DMA arena. */
	static const struct {
		unsigned off, lo, hi, size, db, status;
	} windows[] = {
		{0x28, 0x08, 0x0c, 0x10, 0x18, 0x2c},
		{0x2c, 0x2c, 0x30, 0x34, 0x3c, 0x44},
	};
	if (!wifi.fw || wifi.transfer_seen) return;
	for (unsigned i = 0; i < 2; ++i) {
		unsigned base = boot_window(windows[i].off, windows[i].status);
		if (!base) continue;
		uint32_t done = rd(wifi.bar, base + windows[i].status);
		uint32_t seq = rd(wifi.bar, base + windows[i].db) & 0x3fffffffu;
		if ((done >> 30) != 2 || !seq ||
		    seq == (i ? wifi.bhie_initial : wifi.bhi_initial) ||
		    (i && (done & 0x3fffffffu) != seq)) continue;
		uint32_t bytes = rd(wifi.bar, base + windows[i].size);
		uint32_t lo = rd(wifi.bar, base + windows[i].lo);
		uint32_t hi = rd(wifi.bar, base + windows[i].hi);
		if (!bytes || hi || lo < MARBLE_WIFI_DMA_IOVA + 4096u ||
		    lo - MARBLE_WIFI_DMA_IOVA >= MARBLE_WIFI_DMA_BYTES ||
		    bytes > MARBLE_WIFI_DMA_BYTES - (lo - MARBLE_WIFI_DMA_IOVA) ||
		    marble_wifi_dma_arena_map(&wifi.arena,
		    (void *)(wifi.wc + (lo - MARBLE_WIFI_DMA_IOVA)), bytes) != lo)
			continue;
		wifi.transfer_seen = 1;
		record(i ? "bhie-transfer" : "bhi-transfer", bytes, seq);
		break;
	}
}

static void
poll(void)
{
	observe_transfer();
	uint32_t bits = rd(wifi.dbi, WIFI_MSI_STATUS);
	if (bits && bits != UINT32_MAX) {
		wr(wifi.dbi, WIFI_MSI_STATUS, bits);
		if (!wifi.msi_seen++) record("msi-observed", bits, 0);
		nw_wifi_irq_pending(bits);
	}
	nw_wifi_poll();
}

static void
dump_mhi_diag(const char *tag)
{
	uint32_t cmd = rd(wifi.cfg, 4);
	uint32_t msien = rd(wifi.dbi, WIFI_MSI_EN);
	uint32_t msist = rd(wifi.dbi, WIFI_MSI_STATUS);
	uint32_t mhictrl = wifi.bar_bytes >= 0x50u ? rd(wifi.bar, 0x38u) : UINT32_MAX;
	uint32_t mhist = wifi.bar_bytes >= 0x50u ? rd(wifi.bar, 0x48u) : UINT32_MAX;
	unsigned bhi = boot_window(0x28u, 0x3cu);
	uint32_t ee = bhi ? rd(wifi.bar, bhi + 0x28u) : UINT32_MAX;
	uint32_t bhst = bhi ? rd(wifi.bar, bhi + 0x2cu) : UINT32_MAX;
	uint32_t bherr = bhi ? rd(wifi.bar, bhi + 0x30u) : UINT32_MAX;
	uint32_t d1 = bhi ? rd(wifi.bar, bhi + 0x34u) : UINT32_MAX;
	uint32_t d2 = bhi ? rd(wifi.bar, bhi + 0x38u) : UINT32_MAX;
	uint32_t d3 = bhi ? rd(wifi.bar, bhi + 0x3cu) : UINT32_MAX;
	char line1[192], line2[192];
	int n1 = snprintf(line1, sizeof(line1),
	    "MARBLE WIFI MHI1: %s cmd=%#x msien=%#x msist=%#x ctrl=%#x st=%#x\n",
	    tag, cmd, msien, msist, mhictrl, mhist);
	if (n1 > 0 && (size_t)n1 < sizeof(line1)) marble_log_append(line1, n1);
	int n2 = snprintf(line2, sizeof(line2),
	    "MARBLE WIFI MHI2: %s ee=%#x bhst=%#x err=%#x d=%#x/%#x/%#x\n",
	    tag, ee, bhst, bherr, d1, d2, d3);
	if (n2 > 0 && (size_t)n2 < sizeof(line2)) marble_log_append(line2, n2);
	marble_log_sync();
}

static void
driver_log(int level, const char *line)
{
	/* Keep ring output bounded and printable; log level <= drv_level messages
	 * alongside the fixed MHI firmware marker. */
	static const char message[] = "MHI did not load image";
	static unsigned drv_logs;
	if (!line || level > (int)wifi_cfg.drv_level) return;
	for (const char *p = line; *p; ++p) {
		if (!strncmp(p, message, sizeof(message) - 1)) {
			record("mhi-image-error", (unsigned)level, 0);
			break;
		}
	}
	if (level <= 3) {
		size_t epos = 0;
		for (; line[epos] && epos < sizeof(last_drv_err) - 1u; ++epos) {
			unsigned char ch = (unsigned char)line[epos];
			if (ch == '\n' || ch == '\r') break;
			last_drv_err[epos] = (ch >= 0x20u && ch < 0x7fu) ? (char)ch : '?';
		}
		last_drv_err[epos] = '\0';
	}
	if (drv_logs >= 64u) return;
	++drv_logs;
	char out[176];
	int n = snprintf(out, sizeof(out), "MARBLE WIFI DRV: %d ", level);
	if (n <= 0 || (size_t)n >= sizeof(out) - 2u) return;
	size_t pos = (size_t)n;
	for (size_t i = 0; line[i] && pos < sizeof(out) - 2u && i < 140u; ++i) {
		unsigned char ch = (unsigned char)line[i];
		if (ch == '\n' || ch == '\r') break;
		out[pos++] = (ch >= 0x20u && ch < 0x7fu) ? (char)ch : '?';
	}
	out[pos++] = '\n';
	marble_log_append(out, (int)pos);
}

static int
control_send(void *context, uint64_t session, const void *bytes, size_t length)
{
	(void)context;
	(void)session;
	(void)bytes;
	(void)length;
	return NW_CONTROL_SEND_CLOSED;
}

static void
control_wake(void *context)
{
	(void)context;
}

static void
ev_scan_done(void)
{
	if (net_host_events && net_host_events->scan_done)
		net_host_events->scan_done();
}

static void
ev_connect_done(int result)
{
	if (net_host_events && net_host_events->connect_done)
		net_host_events->connect_done(result);
}

static void
ev_link_lost(int reason)
{
	if (net_host_events && net_host_events->link_lost)
		net_host_events->link_lost(reason);
}

static void
ev_rx(const uint8_t *eth, size_t len)
{
	if (net_host_events && net_host_events->rx)
		net_host_events->rx(eth, len);
}

static void
ev_rx_flush(void)
{
	if (net_host_events && net_host_events->rx_flush)
		net_host_events->rx_flush();
}

static void
ev_rx_packet(void *context, size_t length, nw_packet_reader reader)
{
	if (net_host_events && net_host_events->rx_packet)
		net_host_events->rx_packet(context, length, reader);
}

static void
ev_link_update(const struct nw_wifi_status *st)
{
	if (!st || !net_host_events || !net_host_events->link_update) return;
	struct marble_wifi_status copy;
	memcpy(&copy, st, sizeof(copy));
	net_host_events->link_update(&copy);
}

static void
net_set_events_op(const struct marble_wifi_events *ev)
{
	static const struct nw_wifi_events nw_ev = {
		.scan_done = ev_scan_done,
		.connect_done = ev_connect_done,
		.link_lost = ev_link_lost,
		.rx = ev_rx,
		.rx_flush = ev_rx_flush,
		.rx_packet = ev_rx_packet,
		.link_update = ev_link_update,
	};
	net_host_events = ev;
	if (ev) nw_wifi_set_events(&nw_ev);
}

static int
net_bss_get_op(int i, struct marble_wifi_bss_info *out)
{
	struct nw_bss_info bss;
	int rc = nw_wifi_bss_get(i, &bss);
	if (rc == 0 && out) memcpy(out, &bss, sizeof(*out));
	return rc;
}

static void
net_status_get_op(struct marble_wifi_status *st)
{
	if (!st) return;
	struct nw_wifi_status nst;
	nw_wifi_status_get(&nst);
	memcpy(st, &nst, sizeof(*st));
}

static void
net_wake_op(void)
{
}

static int
net_scan_op(const uint8_t *ssid, size_t len)
{
	(void)ssid;
	(void)len;
	if (__atomic_load_n(&self_scan_sess, __ATOMIC_ACQUIRE) != 0) {
		__atomic_store_n(&self_scan_ui_req, 1, __ATOMIC_RELEASE);
		return 0;
	}
	return nw_wifi_scan(ssid, len);
}

static const struct marble_wifi_net_ops net_ops = {
	.set_events = net_set_events_op,
	.scan = net_scan_op,
	.bss_count = nw_wifi_bss_count,
	.bss_get = net_bss_get_op,
	.connect = nw_wifi_connect,
	.disconnect = nw_wifi_disconnect,
	.power = nw_wifi_power,
	.tx_packet = nw_wifi_tx_packet,
	.status_get = net_status_get_op,
	.wake = net_wake_op,
};

static uint16_t
ctl_r16(const uint8_t *p)
{
	return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t
ctl_r32(const uint8_t *p)
{
	return (uint32_t)ctl_r16(p) | ((uint32_t)ctl_r16(p + 2) << 16);
}

static uint64_t
ctl_r64(const uint8_t *p)
{
	return (uint64_t)ctl_r32(p) | ((uint64_t)ctl_r32(p + 4) << 32);
}

static void
ctl_w16(uint8_t *p, uint16_t v)
{
	p[0] = (uint8_t)v;
	p[1] = (uint8_t)(v >> 8);
}

static void
ctl_w32(uint8_t *p, uint32_t v)
{
	ctl_w16(p, (uint16_t)v);
	ctl_w16(p + 2, (uint16_t)(v >> 16));
}

static void
ctl_w64(uint8_t *p, uint64_t v)
{
	ctl_w32(p, (uint32_t)v);
	ctl_w32(p + 4, (uint32_t)(v >> 32));
}

static int
self_scan_reader(void *ctx, void *dst, size_t len)
{
	memcpy(dst, ctx, len);
	return 0;
}

static int
self_scan_send(uint16_t op, uint32_t seq, uint64_t gen)
{
	uint8_t msg[NW_CONTROL_HEADER_SIZE + 40u];
	size_t total = NW_CONTROL_HEADER_SIZE;
	memset(msg, 0, sizeof(msg));
	if (op == NW_CONTROL_SCAN) {
		ctl_w16(msg + NW_CONTROL_HEADER_SIZE, NW_CONTROL_ATTR_SCAN_SSIDS);
		ctl_w16(msg + NW_CONTROL_HEADER_SIZE + 2u, 4u + 33u);
		total += 40u;
	}
	ctl_w32(msg + 0, NW_CONTROL_MAGIC);
	ctl_w16(msg + 4, NW_CONTROL_VERSION);
	ctl_w16(msg + 6, NW_CONTROL_REQUEST);
	ctl_w16(msg + 8, op);
	ctl_w32(msg + 12, seq);
	ctl_w32(msg + 16, (uint32_t)total);
	ctl_w64(msg + 24, self_scan_sess);
	ctl_w64(msg + 32, gen);
	return nw_wifi_control_receive(self_scan_sess, total,
	    self_scan_reader, msg);
}

/* Open-network join: attribute blocks are u16 type, u16 length+4, payload,
 * padded to four bytes. The codec lives in the renamed bundle, so this file
 * keeps its own framing, exactly like self_scan_send above. */
static int
join_attr_put(uint8_t *msg, size_t capacity, size_t *at, unsigned type,
    const void *bytes, size_t length)
{
	size_t block = (length + 7u) & ~(size_t)3u;
	if (*at < NW_CONTROL_HEADER_SIZE || block > capacity - *at) return -1;
	ctl_w16(msg + *at, (uint16_t)type);
	ctl_w16(msg + *at + 2u, (uint16_t)(length + 4u));
	if (length && bytes) memcpy(msg + *at + 4u, bytes, length);
	*at += block;
	return 0;
}

static int
join_attr_put_u32(uint8_t *msg, size_t capacity, size_t *at, unsigned type,
    uint32_t value)
{
	uint8_t bytes[4];
	ctl_w32(bytes, value);
	return join_attr_put(msg, capacity, at, type, bytes, sizeof(bytes));
}

static const uint8_t *
join_attr_find(const uint8_t *msg, size_t length, unsigned type, size_t *out)
{
	size_t at = NW_CONTROL_HEADER_SIZE;
	if (out) *out = 0;
	if (!msg || length < NW_CONTROL_HEADER_SIZE) return NULL;
	while (at + 4u <= length) {
		unsigned found = ctl_r16(msg + at);
		size_t size = ctl_r16(msg + at + 2u);
		if (size < 4u || size > length - at) return NULL;
		if (found == type) {
			if (out) *out = size - 4u;
			return msg + at + 4u;
		}
		at += (size + 3u) & ~(size_t)3u;
	}
	return NULL;
}

static void
self_join_clear(void)
{
	memset(&self_join_target, 0, sizeof(self_join_target));
	self_join_scanned = 0;
	__atomic_store_n(&self_join_consumed, 1, __ATOMIC_RELEASE);
	self_join_status = 0;
	self_join_seq = 0;
	self_join_deadline = 0;
	self_join_wait_from = 0;
	self_join_tries = 0;
	__atomic_store_n(&self_join_replies, 0, __ATOMIC_RELEASE);
	__atomic_store_n(&self_join_state, MARBLE_JOIN_IDLE, __ATOMIC_RELEASE);
}

/* Runtime thread: adopt the worker's published request exactly once. */
static void
self_join_adopt(void)
{
	int slot;
	if (__atomic_load_n(&self_join_consumed, __ATOMIC_ACQUIRE)) return;
	slot = __atomic_load_n(&self_join_stage_index, __ATOMIC_ACQUIRE);
	self_join_target = self_join_stage[slot];
	self_join_wait_from = 0;
	self_join_scanned = 0;
	__atomic_store_n(&self_join_consumed, 1, __ATOMIC_RELEASE);
}

static void
self_join_fail(int status)
{
	self_join_status = status;
	__atomic_store_n(&self_join_state, MARBLE_JOIN_REPORT, __ATOMIC_RELEASE);
}

static void
self_join_resolve(void)
{
	int count = nw_wifi_bss_count();
	int best = -200;
	/* Only a BSSID that came from the caller pins the choice; a candidate
	 * picked below must not filter out the remaining candidates. */
	int pinned = self_join_target.has_bssid;
	for (int i = 0; i < count; i++) {
		struct nw_bss_info bss;
		if (nw_wifi_bss_get(i, &bss) != 0) continue;
		if (bss.ssid_len != self_join_target.ssid_len ||
		    memcmp(bss.ssid, self_join_target.ssid,
		    self_join_target.ssid_len)) continue;
		if (pinned && memcmp(bss.bssid, self_join_target.bssid, 6u))
			continue;
		if (bss.signal_dbm <= best) continue;
		best = bss.signal_dbm;
		memcpy(self_join_target.bssid, bss.bssid, 6u);
		self_join_target.has_bssid = 1;
		self_join_target.frequency = bss.freq_mhz;
	}
}

/* Open association only: no pairwise/group cipher, no AKM, no MFP. */
static int
self_join_build(uint16_t op, uint32_t seq, uint8_t *msg, size_t capacity,
    size_t *length)
{
	size_t at = NW_CONTROL_HEADER_SIZE;
	memset(msg, 0, capacity);
	if (op == NW_CONTROL_AUTHENTICATE) {
		if (join_attr_put(msg, capacity, &at, NW_CONTROL_ATTR_BSSID,
		    self_join_target.bssid, 6u) ||
		    join_attr_put(msg, capacity, &at, NW_CONTROL_ATTR_SSID,
		    self_join_target.ssid, self_join_target.ssid_len) ||
		    join_attr_put_u32(msg, capacity, &at,
		    NW_CONTROL_ATTR_FREQUENCY, self_join_target.frequency) ||
		    join_attr_put_u32(msg, capacity, &at,
		    NW_CONTROL_ATTR_AUTH_TYPE, 0u) ||
		    join_attr_put_u32(msg, capacity, &at,
		    NW_CONTROL_ATTR_LOCAL_ONLY, 0u)) return -1;
	} else if (op == NW_CONTROL_ASSOCIATE) {
		if (join_attr_put(msg, capacity, &at, NW_CONTROL_ATTR_BSSID,
		    self_join_target.bssid, 6u) ||
		    join_attr_put(msg, capacity, &at, NW_CONTROL_ATTR_SSID,
		    self_join_target.ssid, self_join_target.ssid_len) ||
		    join_attr_put_u32(msg, capacity, &at,
		    NW_CONTROL_ATTR_FREQUENCY, self_join_target.frequency) ||
		    join_attr_put_u32(msg, capacity, &at,
		    NW_CONTROL_ATTR_PAIRWISE_CIPHER, 0u) ||
		    join_attr_put_u32(msg, capacity, &at,
		    NW_CONTROL_ATTR_GROUP_CIPHER, 0u) ||
		    join_attr_put_u32(msg, capacity, &at, NW_CONTROL_ATTR_AKM, 0u) ||
		    join_attr_put_u32(msg, capacity, &at, NW_CONTROL_ATTR_MFP, 0u))
			return -1;
	} else if (op == NW_CONTROL_SET_PORT) {
		if (join_attr_put_u32(msg, capacity, &at,
		    NW_CONTROL_ATTR_AUTHORIZED, 1u)) return -1;
	} else if (op == NW_CONTROL_DEAUTHENTICATE) {
		if (join_attr_put(msg, capacity, &at, NW_CONTROL_ATTR_BSSID,
		    self_deauth_bssid, 6u) ||
		    join_attr_put_u32(msg, capacity, &at, NW_CONTROL_ATTR_REASON,
		    3u)) return -1;
	} else if (op == NW_CONTROL_REPORT_RESULT) {
		if (join_attr_put_u32(msg, capacity, &at,
		    NW_CONTROL_ATTR_STATUS_CODE, (uint32_t)self_join_status) ||
		    join_attr_put_u32(msg, capacity, &at, NW_CONTROL_ATTR_REASON,
		    NW_CONTROL_JOIN_REQUEST)) return -1;
	} else return -1;
	ctl_w32(msg + 0, NW_CONTROL_MAGIC);
	ctl_w16(msg + 4, NW_CONTROL_VERSION);
	ctl_w16(msg + 6, NW_CONTROL_REQUEST);
	ctl_w16(msg + 8, op);
	ctl_w32(msg + 12, seq);
	ctl_w32(msg + 16, (uint32_t)at);
	ctl_w64(msg + 24, self_scan_sess);
	ctl_w64(msg + 32, __atomic_load_n(&self_scan_gen, __ATOMIC_ACQUIRE));
	*length = at;
	return 0;
}

static int
self_join_send(uint16_t op, uint32_t seq)
{
	uint8_t msg[256];
	size_t length = 0;
	uint64_t session = __atomic_load_n(&self_scan_sess, __ATOMIC_ACQUIRE);
	if (!session) return NW_CONTROL_NOT_READY;
	if (self_join_build(op, seq, msg, sizeof(msg), &length)) return NW_CONTROL_INVALID;
	int rc = nw_wifi_control_receive(session, length, self_scan_reader, msg);
	memset(msg, 0, sizeof(msg));
	return rc;
}

/* Leaving a BSS has to reach the AP: without a deauth the access point keeps
 * the station associated and ignores the authentication of the next attempt. */
static void
self_deauth(const uint8_t *bssid)
{
	int rc;
	if (!bssid) return;
	memcpy(self_deauth_bssid, bssid, 6u);
	rc = self_join_send(NW_CONTROL_DEAUTHENTICATE, ++self_deauth_seq | 0x4000u);
	mark("self-deauth", (unsigned)rc, 0);
}

/* Runs on the wireless worker: record and hand the transition to the thread. */
static void
self_join_note(uint16_t kind, uint16_t op, int32_t status, uint32_t seq)
{
	self_join_last_kind = kind;
	self_join_last_op = op;
	self_join_last_status = status;
	self_join_last_seq = (int)seq;
	__atomic_add_fetch(&self_join_replies, 1, __ATOMIC_RELAXED);
}

static void
self_join_input(uint16_t kind, uint16_t op, int32_t status, uint32_t seq,
    const uint8_t *msg, size_t length, uint64_t gen)
{
	int state = __atomic_load_n(&self_join_state, __ATOMIC_ACQUIRE);
	if (kind == NW_CONTROL_EVENT && op == NW_CONTROL_JOIN_REQUEST) {
		size_t ssid_len = 0, bssid_len = 0, freq_len = 0, pass_len = 0;
		/* A staged daemon is the better SME: it keeps the PSK in RAM,
		 * runs the four-way handshake and rekeys. Leave the request to
		 * it instead of racing it with our open-network shortcut. */
		if (nw_wpa_is_staged()) return;
		struct self_join_target *into;
		int slot;
		const uint8_t *ssid = join_attr_find(msg, length,
		    NW_CONTROL_ATTR_SSID, &ssid_len);
		const uint8_t *bssid = join_attr_find(msg, length,
		    NW_CONTROL_ATTR_BSSID, &bssid_len);
		const uint8_t *freq = join_attr_find(msg, length,
		    NW_CONTROL_ATTR_FREQUENCY, &freq_len);
		const uint8_t *pass = join_attr_find(msg, length,
		    NW_CONTROL_ATTR_PASSWORD, &pass_len);
		if (!ssid || !ssid_len || ssid_len > 32u) return;
		slot = 1 - __atomic_load_n(&self_join_stage_index, __ATOMIC_ACQUIRE);
		into = &self_join_stage[slot];
		memset(into, 0, sizeof(*into));
		memcpy(into->ssid, ssid, ssid_len);
		into->ssid_len = (uint8_t)ssid_len;
		if (bssid && bssid_len == 6u) {
			memcpy(into->bssid, bssid, 6u);
			into->has_bssid = 1;
		}
		if (freq && freq_len == 4u) into->frequency = ctl_r32(freq);
		if (pass && pass_len) into->password_len = (uint32_t)pass_len;
		__atomic_store_n(&self_scan_gen, gen, __ATOMIC_RELEASE);
		self_join_status = 0;
		self_join_deadline = 0;
		__atomic_store_n(&self_join_stage_index, slot, __ATOMIC_RELEASE);
		__atomic_store_n(&self_join_consumed, 0, __ATOMIC_RELEASE);
		__atomic_store_n(&self_join_state, MARBLE_JOIN_AUTH_SEND,
		    __ATOMIC_RELEASE);
		return;
	}
	if (kind == NW_CONTROL_EVENT && op == NW_CONTROL_DISCONNECT_REQUEST) {
		if (nw_wpa_is_staged()) return;
		if (state != MARBLE_JOIN_IDLE)
			self_join_fail(NW_CONTROL_TIMED_OUT);
		__atomic_store_n(&self_deauth_req, 1, __ATOMIC_RELEASE);
		return;
	}
	if (state == MARBLE_JOIN_IDLE) return;
	self_join_note(kind, op, status, seq);
	if (kind == NW_CONTROL_EVENT && op == NW_CONTROL_DISCONNECTED) {
		self_join_fail(NW_CONTROL_TIMED_OUT);
		return;
	}
	/* The auth submission only means "started": the outcome is the auth
	 * frame mac80211 reports back, exactly what wpa_supplicant waits for
	 * before it asks to associate. */
	if (kind == NW_CONTROL_EVENT && op == NW_CONTROL_AUTH_FRAME) {
		size_t frame_len = 0;
		const uint8_t *frame = join_attr_find(msg, length,
		    NW_CONTROL_ATTR_FRAME, &frame_len);
		if (state != MARBLE_JOIN_AUTH_RESULT_WAIT) return;
		if (!frame || frame_len < 30u) {
			self_join_fail(NW_CONTROL_DRIVER_FAILED);
			return;
		}
		if ((unsigned)frame[28] | ((unsigned)frame[29] << 8))
			self_join_fail(NW_CONTROL_AUTH_FAILED);
		else
			__atomic_store_n(&self_join_state, MARBLE_JOIN_ASSOC_SEND,
			    __ATOMIC_RELEASE);
		return;
	}
	if (kind == NW_CONTROL_EVENT &&
	    (op == NW_CONTROL_AUTH_TIMEOUT || op == NW_CONTROL_ASSOC_TIMEOUT)) {
		/* A timeout is not a wrong key: NW_RES_BAD_KEY makes iOS delete the
		 * saved network and ask for the password again. */
		self_join_fail(NW_CONTROL_TIMED_OUT);
		return;
	}
	if (kind == NW_CONTROL_EVENT && op == NW_CONTROL_ASSOC_RESULT) {
		size_t code_len = 0;
		const uint8_t *code = join_attr_find(msg, length,
		    NW_CONTROL_ATTR_STATUS_CODE, &code_len);
		if (state != MARBLE_JOIN_ASSOC_WAIT) return;
		if (code && code_len == 4u && ctl_r32(code) == 0u) {
			__atomic_store_n(&self_join_state, MARBLE_JOIN_PORT_SEND,
			    __ATOMIC_RELEASE);
		} else self_join_fail(status ? status : NW_CONTROL_DRIVER_FAILED);
		return;
	}
	if (kind != NW_CONTROL_REPLY) return;
	/* The driver echoes our sequence number, so a reply from an earlier
	 * request cannot move this one even when the generation changed. */
	if (seq != self_join_seq) return;
	if (status == NW_CONTROL_STALE || status == NW_CONTROL_NOT_READY) {
		/* The generation moved under the request. The retry path resends
		 * it with whatever generation the session last reported. */
		self_join_deadline = 0;
		return;
	}
	if (status) { self_join_fail(status); return; }
	if (op == NW_CONTROL_AUTHENTICATE && state == MARBLE_JOIN_AUTH_WAIT) {
		__atomic_store_n(&self_join_state, MARBLE_JOIN_AUTH_RESULT_WAIT,
		    __ATOMIC_RELEASE);
		self_join_deadline = 0;
	} else if (op == NW_CONTROL_SET_PORT && state == MARBLE_JOIN_PORT_WAIT) {
		__atomic_store_n(&self_join_state, MARBLE_JOIN_DONE,
		    __ATOMIC_RELEASE);
	}
}

/* Runs on the runtime thread, the only caller of self_join_send. */
static int
self_join_poll(uint64_t now)
{
	int state = __atomic_load_n(&self_join_state, __ATOMIC_ACQUIRE);
	int rc;
	if (__atomic_exchange_n(&self_deauth_req, 0, __ATOMIC_ACQ_REL)) {
		struct nw_wifi_status st;
		int sent = 0;
		nw_wifi_status_get(&st);
		if (st.state == NW_STA_UP) {
			self_deauth(st.bssid);
			sent = 1;
		} else if (self_connected_bssid[0] || self_connected_bssid[1] ||
		    self_connected_bssid[2] || self_connected_bssid[3] ||
		    self_connected_bssid[4] || self_connected_bssid[5]) {
			/* The status already fell back to idle, but the AP still has
			 * us associated, so the next authentication is ignored. */
			self_deauth(self_connected_bssid);
			sent = 1;
		}
		/* Report "busy" once when there is no join to drive, so the caller
		 * keeps polling instead of dropping the request on the floor. */
		if (state == MARBLE_JOIN_IDLE) return sent;
	}
	switch (state) {
	case MARBLE_JOIN_IDLE:
		return 0;
	case MARBLE_JOIN_AUTH_SEND:
		self_join_adopt();
		if (self_join_target.password_len) {
			mark("self-join-keyed", self_join_target.password_len, 0);
			self_join_fail(NW_CONTROL_UNSUPPORTED);
			return 1;
		}
		if (!self_join_target.has_bssid || !self_join_target.frequency)
			self_join_resolve();
		if (!self_join_target.has_bssid || !self_join_target.frequency) {
			/* The UI may be listing a network that the last scan did not
			 * return (the AP was mid-restart, or the entry aged out). Ask
			 * for one scan of exactly this SSID and use its result. */
			if (!self_join_scanned) {
				uint64_t gen = __atomic_load_n(&self_scan_gen,
				    __ATOMIC_ACQUIRE);
				self_join_scanned = 1;
				self_join_scans_before = nw_wifi_stats.scans;
				self_join_deadline = now + MARBLE_JOIN_SCAN_WAIT_MS;
				/* One scan on the control channel; the UI-facing
				 * nw_wifi_scan() only asks mainline to request it. */
				rc = self_scan_send(NW_CONTROL_SCAN,
				    ++self_scan_seq, gen);
				mark("self-join-scan", self_join_target.ssid_len,
				    (unsigned)rc);
				return 1;
			}
			if (nw_wifi_stats.scans == self_join_scans_before &&
			    now < self_join_deadline) return 1;
			if (!self_join_target.has_bssid ||
			    !self_join_target.frequency) {
				mark("self-join-nobss",
				    self_join_target.ssid_len, 0);
				self_join_fail(NW_CONTROL_NOT_FOUND);
				return 1;
			}
		}
		/* A scan that was already running would otherwise turn the first
		 * auth into an off-channel attempt, so wait for it (bounded). */
		if (!self_join_wait_from) self_join_wait_from = now;
		if (__atomic_load_n(&self_scan_state, __ATOMIC_ACQUIRE) == 4 &&
		    now - self_join_wait_from < MARBLE_JOIN_SCAN_WAIT_MS) return 1;
		self_join_tries = 1;
		self_join_seq = 1;
		self_join_deadline = now + MARBLE_JOIN_REPLY_MS;
		__atomic_store_n(&self_join_state, MARBLE_JOIN_AUTH_WAIT,
		    __ATOMIC_RELEASE);
		rc = self_join_send(NW_CONTROL_AUTHENTICATE, self_join_seq);
		mark("self-join-auth", self_join_target.frequency, (unsigned)rc);
		if (rc) self_join_fail(rc);
		return 1;
	case MARBLE_JOIN_AUTH_RESULT_WAIT:
		if (!self_join_deadline) {
			self_join_deadline = now + MARBLE_JOIN_AUTH_RESULT_MS;
			return 1;
		}
		if (now < self_join_deadline) return 1;
		mark("self-join-noauth", (unsigned)state,
		    (unsigned)__atomic_load_n(&self_join_replies, __ATOMIC_RELAXED));
		self_join_fail(NW_CONTROL_AUTH_FAILED);
		return 1;
	case MARBLE_JOIN_ASSOC_SEND:
		self_join_tries = 1;
		self_join_seq++;
		self_join_deadline = now + MARBLE_JOIN_REPLY_MS;
		__atomic_store_n(&self_join_state, MARBLE_JOIN_ASSOC_WAIT,
		    __ATOMIC_RELEASE);
		rc = self_join_send(NW_CONTROL_ASSOCIATE, self_join_seq);
		mark("self-join-assoc", self_join_target.frequency, (unsigned)rc);
		if (rc) self_join_fail(rc);
		return 1;
	case MARBLE_JOIN_PORT_SEND:
		self_join_tries = 1;
		self_join_seq++;
		self_join_deadline = now + MARBLE_JOIN_REPLY_MS;
		__atomic_store_n(&self_join_state, MARBLE_JOIN_PORT_WAIT,
		    __ATOMIC_RELEASE);
		rc = self_join_send(NW_CONTROL_SET_PORT, self_join_seq);
		mark("self-join-port", 0, (unsigned)rc);
		if (rc) self_join_fail(rc);
		return 1;
	case MARBLE_JOIN_AUTH_WAIT:
	case MARBLE_JOIN_ASSOC_WAIT:
	case MARBLE_JOIN_PORT_WAIT:
		/* Going back to the Settings list must win over a join that is not
		 * producing anything: drop it and let the UI scan run. */
		if (__atomic_load_n(&self_scan_ui_req, __ATOMIC_ACQUIRE) &&
		    now - self_join_wait_from >= MARBLE_JOIN_ABORT_GRACE_MS) {
			mark("self-join-abort", (unsigned)state,
			    (unsigned)__atomic_load_n(&self_join_replies,
			    __ATOMIC_RELAXED));
			mark("self-join-last", (unsigned)((self_join_last_kind << 8) |
			    (self_join_last_op & 0xff)),
			    (unsigned)((self_join_last_status << 8) |
			    (self_join_last_seq & 0xff)));
			self_join_fail(NW_CONTROL_TIMED_OUT);
			return 1;
		}
		if (now < self_join_deadline) return 1;
		if (self_join_tries < MARBLE_JOIN_TRIES) {
			int op = state == MARBLE_JOIN_AUTH_WAIT ?
			    NW_CONTROL_AUTHENTICATE :
			    state == MARBLE_JOIN_ASSOC_WAIT ? NW_CONTROL_ASSOCIATE :
			    NW_CONTROL_SET_PORT;
			self_join_tries++;
			self_join_seq++;
			self_join_deadline = now + MARBLE_JOIN_REPLY_MS;
			rc = self_join_send((uint16_t)op, self_join_seq);
			mark("self-join-retry", (unsigned)state,
			    (unsigned)self_join_tries);
			if (rc) self_join_fail(rc);
			return 1;
		}
		mark("self-join-timeout", (unsigned)state,
		    (unsigned)__atomic_load_n(&self_join_replies, __ATOMIC_RELAXED));
		mark("self-join-last", (unsigned)((self_join_last_kind << 8) |
		    (self_join_last_op & 0xff)),
		    (unsigned)((self_join_last_status << 8) |
		    (self_join_last_seq & 0xff)));
		self_join_fail(NW_CONTROL_TIMED_OUT);
		return 1;
	case MARBLE_JOIN_REPORT:
		rc = self_join_send(NW_CONTROL_REPORT_RESULT, self_join_seq);
		mark("self-join-failed", (unsigned)self_join_status, (unsigned)rc);
		self_join_clear();
		return 1;
	case MARBLE_JOIN_DONE:
		memcpy(self_connected_bssid, self_join_target.bssid, 6u);
		mark("self-join-up", self_join_target.ssid_len,
		    self_join_target.frequency);
		self_join_clear();
		return 1;
	default:
		self_join_clear();
		return 0;
	}
}

static int
ctl_transport_send(void *context, uint64_t session, const void *bytes, size_t length)
{
	(void)context;
	if (self_scan_sess && session == self_scan_sess) {
		if (bytes && length >= NW_CONTROL_HEADER_SIZE) {
			const uint8_t *p = (const uint8_t *)bytes;
			uint16_t kind = ctl_r16(p + 6);
			uint16_t op = ctl_r16(p + 8);
			int32_t status = (int32_t)ctl_r32(p + 20);
			uint64_t gen = ctl_r64(p + 32);
			if (gen != 0) {
				__atomic_store_n(&self_scan_gen, gen,
				    __ATOMIC_RELEASE);
			}
			self_join_input(kind, op, status, ctl_r32(p + 12), p,
			    length, gen);
			if (kind == NW_CONTROL_REPLY && op == NW_CONTROL_INFO) {
				self_scan_status = status;
				if (__atomic_load_n(&self_scan_state,
				    __ATOMIC_ACQUIRE) == 1) {
					__atomic_store_n(&self_scan_state, 2,
					    __ATOMIC_RELEASE);
				}
			} else if (kind == NW_CONTROL_REPLY && op == NW_CONTROL_SCAN) {
				self_scan_status = status;
				if (status != 0) {
					int next = (status == NW_CONTROL_STALE ||
					    status == NW_CONTROL_NOT_READY) ? 5 : 3;
					__atomic_store_n(&self_scan_state, next,
					    __ATOMIC_RELEASE);
				}
			} else if (kind == NW_CONTROL_EVENT &&
			    op == NW_CONTROL_SCAN_DONE) {
				self_scan_status = status;
				__atomic_store_n(&self_scan_state, 3,
				    __ATOMIC_RELEASE);
			}
		}
		return NW_CONTROL_SEND_OK;
	}
	if (!ctl_host_transport.send) return NW_CONTROL_SEND_CLOSED;
	return ctl_host_transport.send(ctl_host_transport.context, session, bytes, length);
}

static void
ctl_transport_wake(void *context)
{
	(void)context;
	if (ctl_host_transport.wake)
		ctl_host_transport.wake(ctl_host_transport.context);
}

static int
ctl_transport_set_op(const struct marble_wifi_ctl_transport *transport)
{
	static const struct nw_control_transport nw_t = {
		.send = ctl_transport_send,
		.wake = ctl_transport_wake,
	};
	if (!transport || !transport->send) return NW_CONTROL_INVALID;
	ctl_host_transport = *transport;
	return nw_wifi_control_transport_set(&nw_t);
}

static int
ctl_attach_op(uint64_t *session)
{
	self_join_clear(); /* a real supplicant owns association from here on */
	if (self_scan_sess) {
		nw_wifi_control_detach(self_scan_sess);
		self_scan_sess = 0;
		__atomic_store_n(&self_scan_state, 0, __ATOMIC_RELEASE);
	}
	return nw_wifi_control_attach(session);
}

static void
ctl_wake_op(void)
{
}

static const struct marble_wifi_ctl_ops ctl_ops = {
	.transport_set = ctl_transport_set_op,
	.attach = ctl_attach_op,
	.detach = nw_wifi_control_detach,
	.receive = nw_wifi_control_receive,
	.writable = nw_wifi_control_writable,
	.wake = ctl_wake_op,
};

static unsigned
freq_to_chan(uint32_t mhz)
{
	if (mhz >= 2412u && mhz <= 2472u) return (mhz - 2407u) / 5u;
	if (mhz == 2484u) return 14u;
	if (mhz >= 5000u && mhz <= 5900u) return (mhz - 5000u) / 5u;
	if (mhz >= 5955u && mhz <= 7115u) return (mhz - 5950u) / 5u;
	return mhz;
}

static void
log_scan_results(void)
{
	net_last_scans = nw_wifi_stats.scans;
	int count = nw_wifi_bss_count();
	unsigned ucount = count > 0 ? (unsigned)count : 0u;
	mark("scan-complete", net_last_scans, ucount);
	if (net_scan_logs >= 3u || count <= 0) return;
	++net_scan_logs;
	int limit = count < 8 ? count : 8;
	for (int i = 0; i < limit; ++i) {
		struct nw_bss_info bss;
		if (nw_wifi_bss_get(i, &bss) != 0) continue;
		char ssid[33];
		size_t slen = bss.ssid_len <= 32u ? bss.ssid_len : 32u;
		for (size_t j = 0; j < slen; ++j) {
			unsigned char ch = bss.ssid[j];
			ssid[j] = (ch >= 0x20u && ch < 0x7fu) ? (char)ch : '?';
		}
		ssid[slen] = '\0';
		char line[160];
		int n = snprintf(line, sizeof(line),
		    "MARBLE WIFI AP: %02x:%02x:%02x:%02x:%02x:%02x ch=%u rssi=%d ssid=%s\n",
		    bss.bssid[0], bss.bssid[1], bss.bssid[2],
		    bss.bssid[3], bss.bssid[4], bss.bssid[5],
		    freq_to_chan(bss.freq_mhz), (int)bss.signal_dbm, ssid);
		if (n > 0 && (size_t)n < sizeof(line)) marble_log_append(line, n);
	}
	marble_log_sync();
}

static void
halt(void)
{
	/* A shim fatal can occur while preemption is disabled. No storage
	 * sync or sleeping from this callback. */
	static const char message[] = "MARBLE WIFI RUNTIME: driver-fatal\n";
	wr(wifi.dbi, WIFI_MSI_EN, 0);
	uint32_t command = rd(wifi.cfg, 4);
	if (command != UINT32_MAX) wr(wifi.cfg, 4, command & 0xfffbu);
	marble_log_append(message, sizeof(message) - 1);
	panic("MARBLE Wi-Fi shim reported a fatal error: %s",
	    last_drv_err[0] ? last_drv_err : "none");
}

static int
capability_error(const char *reason, unsigned at, uint32_t raw, int error)
{
	/* Preserve the rejected value before returning, including failures that
	 * precede msi-cap. No new config reads or writes are needed for this. */
	char line[128];
	int n = snprintf(line, sizeof(line),
	    "MARBLE WIFI CAPS: reject=%s offset=%#x raw=%#x errno=%d\n",
	    reason, at, raw, error);
	if (n > 0 && (size_t)n < sizeof(line)) marble_log_append(line, n);
	marble_log_sync();
	return error;
}

static int
capabilities(void)
{
	uint32_t link = rd(wifi.cfg, 0x34);
	unsigned at = link & 255u;
	uint64_t visited = 0;
	while (at) {
		/* For a bad pointer, raw is its source link, not an unsafe read at
		 * that pointer. The rejected offset is always reported separately. */
		if (at < 0x40u || at > 0xfcu || (at & 3))
			return capability_error("pointer", at, link, EIO);
		if (visited & (UINT64_C(1) << (at / 4)))
			return capability_error("cycle", at, link, EIO);
		visited |= UINT64_C(1) << (at / 4);
		uint32_t v = rd(wifi.cfg, at);
		if (v == UINT32_MAX)
			return capability_error("read-all-ones", at, v, EIO);
		if ((v & 255u) == 5u) {
			/* Both 32-bit and 64-bit MSI capabilities are valid. QCA6490
			 * advertises 32-bit 32-vector MSI (raw=0x010a7005, bit 23=0),
			 * and nw_pci.c handles both layouts via bit 23. */
			if (wifi.msi)
				return capability_error("msi-duplicate", at, v, ENOTSUP);
			if (at > 0xf0u)
				return capability_error("msi-offset", at, v, ENOTSUP);
			wifi.msi_mmc = (v >> 17) & 7u;
			record("msi-cap", at, wifi.msi_mmc | (((v >> 23) & 1u) << 8));
			wifi.msi = at;
		}
		if ((v & 255u) == 0x10u) {
			if (wifi.pcie)
				return capability_error("pcie-duplicate", at, v, EIO);
			if (at > 0xecu)
				return capability_error("pcie-offset", at, v, EIO);
			wifi.pcie = at;
		}
		link = v;
		at = (v >> 8) & 255u;
	}
	if (!wifi.msi)
		return capability_error("msi-missing", 0, link, ENXIO);
	if (!wifi.pcie)
		return capability_error("pcie-missing", 0, link, ENXIO);
	return 0;
}

static void
release_unexposed(void)
{
	if (wifi.wc) ml_io_unmap(wifi.wc, MARBLE_WIFI_DMA_BYTES);
	if (wifi.backing) IOFreeContiguous(wifi.backing, MARBLE_WIFI_DMA_BYTES);
	if (wifi.tables) IOFreeContiguous(wifi.tables, XNU_PAGE);
	if (wifi.extents) IOFreeData(wifi.extents, 16384u * sizeof(*wifi.extents));
}

void marble_wifi_runtime_configure(uint32_t, uint32_t, uint32_t);
void marble_wifi_runtime_set_net(const void *, int, uint32_t);
int marble_wifi_runtime_start(uint32_t, uint32_t, uint32_t, uint32_t);

void
marble_wifi_runtime_configure(uint32_t fw_mode, uint32_t mhi_wait_ms,
    uint32_t drv_level)
{
	wifi_cfg.fw_mode = fw_mode <= MARBLE_WIFI_FW_MODE_AUTO ?
	    fw_mode : MARBLE_WIFI_FW_MODE_AUTO;
	marble_wifi_firmware_set_mode(wifi_cfg.fw_mode);
	if (mhi_wait_ms > 0) {
		wifi_cfg.mhi_wait_ms = mhi_wait_ms <= 180000u ? mhi_wait_ms : 180000u;
	}
	wifi_cfg.drv_level = drv_level <= 7u ? drv_level : 7u;
}

void
marble_wifi_runtime_set_net(const void *host, int enabled, uint32_t reside_ms)
{
	wifi_net_cfg.host = (const struct marble_wifi_host_ops *)host;
	wifi_net_cfg.enabled = enabled ? 1 : 0;
	wifi_net_cfg.reside_ms = reside_ms;
}

int
marble_wifi_runtime_start(uint32_t cfg_pa, uint32_t dbi_pa, uint32_t bar_pa,
    uint32_t bytes)
{
	static const struct marble_wifi_smmu_io io = {
		.read32 = smmu_read, .write32 = smmu_write, .write64 = smmu_write64,
		.sync_tables = sync_tables, .delay_us = smmu_delay, .checkpoint = smmu_checkpoint,
	};
	struct marble_wifi_smmu_grant grant = {
		.owns = owns, .endpoint_blocked = blocked, .allows_dma_diagnostic = allows_diagnostic,
	};
	static const struct lx_platform platform = {
		.now_ms = now_ms, .sleep_ms = IOSleep, .poll = poll, .log = driver_log,
		.halt = halt, .alloc = heap_alloc, .free = heap_free, .dma_alloc = dma_alloc,
		.dma_free = dma_free, .dma_map = dma_map, .dma_sync = dma_sync, .fw_get = firmware,
		.busy_delay_us = IODelay, .preempt_disable = _disable_preemption,
		.preempt_enable = _enable_preemption,
	};
	struct marble_wifi_smmu_result result = {0};
	int error = EIO, started = 0;
	if (wifi.active) return EBUSY;
	wifi.active = 1;
	if (cfg_pa != 0x60100000u || dbi_pa != 0x60000000u ||
	    bar_pa != 0x60400000u || bytes != 0x200000u) return EINVAL;
	mark("map-pcie", bar_pa, bytes);
	wifi.cfg = ml_io_map(cfg_pa, 4096);
	wifi.dbi = ml_io_map(dbi_pa, 4096);
	wifi.bar = ml_io_map(bar_pa, bytes);
	wifi.bar_bytes = bytes;
	if (!wifi.cfg || !wifi.dbi || !wifi.bar) return ENOMEM;
	if (rd(wifi.cfg, 0) != 0x110317cbu || !blocked(NULL)) return EBUSY;
	error = capabilities();
	if (error) return error;
	mark("map-smmu", SMMU_PA, SMMU_GR_BYTES);
	wifi.gr = ml_io_map(SMMU_PA, SMMU_GR_BYTES);
	if (!wifi.gr) return ENOMEM;
	uint32_t id0 = rd(wifi.gr, 0x20), id1 = rd(wifi.gr, 0x24);
	if (id0 != 0x4c017e71u || id1 != 0x6000004bu ||
	    rd(wifi.gr, 0x28) != 0x5111u) return ENOTSUP;

	unsigned cb_count = id1 & 255u;
	unsigned stage2_count = (id1 >> 16) & 255u;
	wifi.cb_base = (2u << ((id1 >> 28) & 7u)) * SMMU_CB_BYTES;
	wifi.smr_count = id0 & 255u;
	for (unsigned i = 0; i < SMMU_ALLOWED_COUNT; ++i) {
		unsigned bank = smmu_allowed_banks[i];
		if (bank >= stage2_count && bank < cb_count)
			wifi.candidates[wifi.candidate_count++] = bank;
	}
	mark("smmu-banks", cb_count, wifi.candidate_count);
	if (!wifi.candidate_count) return EACCES;
	grant.candidates = wifi.candidates;
	grant.candidate_count = wifi.candidate_count;

	mark("wired-alloc", MARBLE_WIFI_DMA_BYTES, XNU_PAGE);
	wifi.tables = IOMallocContiguous(XNU_PAGE, XNU_PAGE, NULL);
	wifi.backing = IOMallocContiguous(MARBLE_WIFI_DMA_BYTES, MARBLE_WIFI_DMA_BLOCK, NULL);
	wifi.extents = IOMallocData(16384u * sizeof(*wifi.extents));
	error = ENOMEM;
	if (!wifi.tables || !wifi.backing || !wifi.extents) goto early;
	wifi.tables_pa = kvtophys((uintptr_t)wifi.tables);
	wifi.backing_pa = kvtophys((uintptr_t)wifi.backing);
	if (!wifi.tables_pa || (wifi.tables_pa & (XNU_PAGE - 1u)) ||
	    wifi.tables_pa > (UINT64_C(1) << 36) - XNU_PAGE ||
	    !wifi.backing_pa || (wifi.backing_pa & (MARBLE_WIFI_DMA_BLOCK - 1u)) ||
	    wifi.backing_pa > (UINT64_C(1) << 36) - MARBLE_WIFI_DMA_BYTES) goto early;
	/* Verify all CPU pages, including the last one, before making the
	 * second mapping or exposing the entire span to the endpoint. */
	for (size_t off = 0; off < MARBLE_WIFI_DMA_BYTES; off += XNU_PAGE)
		if (kvtophys((uintptr_t)wifi.backing + off) != wifi.backing_pa + off) goto early;
	memset(wifi.backing, 0, MARBLE_WIFI_DMA_BYTES);
	flush_dcache64((uintptr_t)wifi.backing, MARBLE_WIFI_DMA_BYTES, 0);
	__asm__ volatile("dsb sy" ::: "memory");
	mark("map-dma-wc", (unsigned)(wifi.backing_pa >> 32), (unsigned)wifi.backing_pa);
	wifi.wc = ml_io_map_unmappable((uintptr_t)wifi.backing_pa, MARBLE_WIFI_DMA_BYTES,
	    XNU_VM_WIMG_WCOMB);
	if (!wifi.wc) goto early;
	error = marble_wifi_dma_arena_init(&wifi.arena, (void *)wifi.wc, wifi.extents, 16384);
	if (error) goto early;
	error = marble_wifi_smmu_commit(&io, &grant, wifi.tables,
	    (uint64_t *)wifi.tables + 512u, wifi.tables_pa, wifi.tables_pa + 4096u,
	    wifi.backing_pa, &result);
	if (error || !result.configured) {
		mark("smmu-rejected", (unsigned)error, result.last_step);
		if (result.conflict.reason) {
			char line[160];
			int n = snprintf(line, sizeof(line),
			    "MARBLE WIFI SMMU CONFLICT: slot=%u reason=%u sid=%#x "
			    "bank=%u smr=%#x s2cr=%#x\n",
			    result.conflict.slot, result.conflict.reason,
			    MARBLE_WIFI_DMA_SID, result.route.bank,
			    result.conflict.smr, result.conflict.s2cr);
			if (n > 0 && (size_t)n < sizeof(line))
				marble_log_append(line, n);
			marble_log_sync();
		}
		for (unsigned i = 0; i < wifi.candidate_count; ++i) {
			if (!wifi.contexts[i]) continue;
			unsigned b = wifi.candidates[i];
			uint32_t smr_v = result.route.slot < wifi.smr_count
			    ? rd(wifi.gr, 0x800u + 4u * result.route.slot)
			    : UINT32_MAX;
			uint32_t s2cr_v = result.route.slot < wifi.smr_count
			    ? rd(wifi.gr, 0xc00u + 4u * result.route.slot)
			    : UINT32_MAX;
			char line[192];
			int n = snprintf(line, sizeof(line),
			    "MARBLE WIFI SMMU: bank=%u slot=%u sctlr=%#x cbar=%#x "
			    "cba2r=%#x tcr2=%#x tcr=%#x mair0=%#x smr=%#x s2cr=%#x\n",
			    b, result.route.slot,
			    rd(wifi.contexts[i], 0x0u),
			    rd(wifi.gr, 0x1000u + 4u * b),
			    rd(wifi.gr, 0x1800u + 4u * b),
			    rd(wifi.contexts[i], 0x10u),
			    rd(wifi.contexts[i], 0x30u),
			    rd(wifi.contexts[i], 0x38u),
			    smr_v, s2cr_v);
			if (n > 0 && (size_t)n < sizeof(line))
				marble_log_append(line, n);
		}
		marble_log_sync();
		if (!result.retain_backing) goto early;
		return error ? error : EIO;
	}

	mark("msi-poll-setup", wifi.msi, wifi.pcie);
	/* Capture DW MSI status, but mask delivery to the GIC: no native
	 * handler is installed in this XNU. The shim can poll MHI even on
	 * hardware where masking also suppresses DBI status. */
	wr(wifi.dbi, WIFI_MSI_EN, 0);
	wr(wifi.dbi, WIFI_MSI_MASK, UINT32_MAX);
	wr(wifi.dbi, WIFI_MSI_LO, MARBLE_WIFI_DMA_IOVA);
	wr(wifi.dbi, WIFI_MSI_HI, 0);
	wr(wifi.dbi, WIFI_MSI_STATUS, UINT32_MAX);
	wr(wifi.dbi, WIFI_MSI_EN, UINT32_MAX);
	error = EIO;
	if (rd(wifi.dbi, WIFI_MSI_MASK) != UINT32_MAX ||
	    rd(wifi.dbi, WIFI_MSI_LO) != MARBLE_WIFI_DMA_IOVA ||
	    rd(wifi.dbi, WIFI_MSI_HI) || rd(wifi.dbi, WIFI_MSI_EN) != UINT32_MAX ||
	    !blocked(NULL)) goto stop;

	static struct nw_board board;
	board = (struct nw_board){.bar = (void *)wifi.bar, .bar_len = wifi.bar_bytes,
	    .device_id = 0x1103, .msi_cap = (uint16_t)wifi.msi, .irq_base = 1000,
	    .cfg_read = cfg_read, .cfg_write = cfg_write, .msi_target = msi_target,
	    .map_phys = reject_phys};
	wifi.ee = UINT32_MAX;
	unsigned mission_at_entry = observe_mhi();
	if (wifi.ee != 0u || mission_at_entry) {
		mark("unexpected-boot-state", wifi.ee, wifi.last_state);
		goto stop;
	}
	unsigned bhi = boot_window(0x28u, 0x2cu);
	unsigned bhie = boot_window(0x2cu, 0x44u);
	if (!bhi) goto stop;
	wifi.bhi_initial = rd(wifi.bar, bhi + 0x18u) & 0x3fffffffu;
	wifi.bhie_initial = bhie ? rd(wifi.bar, bhie + 0x3cu) & 0x3fffffffu : 0;
	mark("bme-enable", result.route.bank, result.route.slot);
	uint32_t command = rd(wifi.cfg, 4);
	if (command == UINT32_MAX || (command & 6u) != 2u) goto stop;
	wr(wifi.cfg, 4, (command & 0xffffu) | 0x406u);
	command = rd(wifi.cfg, 4);
	if (command == UINT32_MAX || (command & 0x406u) != 0x406u) goto stop;
	static const struct nw_control_transport control_transport = {
		.send = control_send,
		.wake = control_wake,
	};
	nw_wifi_set_platform(&platform);
	if (wifi_net_cfg.enabled) {
		if (!wifi_net_cfg.host || !wifi_net_cfg.host->ctl_start) {
			mark("net-ctl-missing", 0, 0);
			error = ENXIO;
			goto stop;
		}
		int ctl_rc = wifi_net_cfg.host->ctl_start(&ctl_ops);
		if (ctl_rc) {
			mark("net-ctl-failed", (unsigned)ctl_rc, 0);
			error = ctl_rc;
			goto stop;
		}
		mark("net-ctl-ready", wifi_net_cfg.reside_ms / 1000u, 0);
	} else {
		int ctrl_rc = nw_wifi_control_transport_set(&control_transport);
		if (ctrl_rc != NW_CONTROL_OK && ctrl_rc != NW_CONTROL_BUSY) {
			mark("control-transport-failed", (unsigned)ctrl_rc, 0);
			goto stop;
		}
	}
	size_t fw_inv = marble_wifi_firmware_inventory();
	mark("fw-inv", (unsigned)(fw_inv >> 10), wifi_cfg.fw_mode);
	log_fw_diag("pre");
	mark("mhi-start", 0, 0);
	nw_wifi_irq_mode(0);
	int rc = nw_wifi_start(&platform, &board);
	if (rc) {
		observe_transfer();
		(void)observe_mhi();
		dump_mhi_diag("start-fail");
		log_fw_diag("start-fail");
		mark("driver-start-failed", (unsigned)rc, (unsigned)wifi.cfg_error);
		goto stop; /* nw_wifi_start handles its own software unwind */
	}
	started = 1;
	uint64_t begin = now_ms();
	uint64_t ready_ms = 0;
	unsigned busy_burst = 0;
	error = ETIMEDOUT;
	for (;;) {
		if (wifi.cfg_error) { error = EIO; break; }
		if (net_started) poll();
		int busy = nw_wifi_step();
		if (wifi.cfg_error) { error = EIO; break; }
		observe_transfer();
		if (!net_started) {
			if (observe_mhi() && nw_wifi_stats.stage >= 4 && wifi.fw) {
				mark("firmware-and-stack-ready", nw_wifi_stats.stage, wifi.msi_seen);
				error = wifi.transfer_seen ? 0 : EIO;
				if (error) {
					mark("transfer-witness-missing", wifi.fw, 0);
					break;
				}
				if (!wifi_net_cfg.enabled) break;
				if (!wifi_net_cfg.host->net_start) {
					mark("net-host-missing", 0, 0);
					error = ENXIO;
					break;
				}
				struct nw_wifi_status st;
				nw_wifi_status_get(&st);
				int net_rc = wifi_net_cfg.host->net_start(st.mac, &net_ops);
				if (net_rc) {
					mark("net-start-failed", (unsigned)net_rc, 0);
					error = net_rc;
					break;
				}
				net_started = 1;
				self_scan_done = 0;
				self_join_clear();
				ready_ms = now_ms();
				mark("net-if-up", ((unsigned)st.mac[4] << 8) | st.mac[5],
				    st.channels);
				nw_wifi_power(1);
				if (nw_wpa_is_staged()) {
					/* Leave the control port free for the daemon;
					 * it drives scan, join and key exchange. */
					mark("self-scan-yield", 0, 0);
					self_scan_sess = 0;
					(void)nw_wifi_scan(NULL, 0);
					mark("net-scan-started", 0, 0);
				} else if (nw_wifi_control_attach(&self_scan_sess) ==
				    NW_CONTROL_OK) {
					__atomic_store_n(&self_scan_state, 1,
					    __ATOMIC_RELEASE);
					self_scan_deadline = ready_ms + 25000u;
					int irc = self_scan_send(NW_CONTROL_INFO, 1u, 0u);
					mark("self-scan-attach",
					    (unsigned)self_scan_sess, (unsigned)irc);
				} else {
					self_scan_sess = 0;
					(void)nw_wifi_scan(NULL, 0);
					mark("net-scan-started", 0, 0);
				}
			} else if (now_ms() - begin >= wifi_cfg.mhi_wait_ms) {
				break;
			}
		} else {
			int sc = __atomic_load_n(&self_scan_state, __ATOMIC_ACQUIRE);
			/* Joining owns the radio: keep UI scans from restarting a
			 * scan state machine in the middle of auth/assoc. */
			int join_busy = self_join_poll(now_ms());
			if (self_scan_sess && !join_busy && sc == 2) {
				__atomic_store_n(&self_scan_state, 4, __ATOMIC_RELEASE);
				self_scan_deadline = now_ms() + 25000u;
				self_scan_retry_at = 0u;
				self_scan_retries = 0u;
				self_scan_seq = 2u;
				uint64_t gen = __atomic_load_n(&self_scan_gen,
				    __ATOMIC_ACQUIRE);
				int src = self_scan_send(NW_CONTROL_SCAN,
				    self_scan_seq, gen);
				mark("self-scan-sent", (unsigned)gen,
				    (unsigned)src);
				if (src != 0) {
					self_scan_status = src;
					__atomic_store_n(&self_scan_state, 3,
					    __ATOMIC_RELEASE);
				}
			} else if (self_scan_sess && !join_busy && sc == 5 &&
			    now_ms() >= self_scan_retry_at) {
				if (self_scan_retries < 4u) {
					++self_scan_retries;
					__atomic_store_n(&self_scan_state, 4,
					    __ATOMIC_RELEASE);
					self_scan_deadline = now_ms() + 25000u;
					self_scan_retry_at = now_ms() + 25u;
					uint64_t gen = __atomic_load_n(&self_scan_gen,
					    __ATOMIC_ACQUIRE);
					int src = self_scan_send(NW_CONTROL_SCAN,
					    ++self_scan_seq, gen);
					mark("self-scan-retry", self_scan_retries,
					    (unsigned)gen);
					if (src != 0) {
						self_scan_status = src;
						__atomic_store_n(&self_scan_state, 3,
						    __ATOMIC_RELEASE);
					}
				} else {
					__atomic_store_n(&self_scan_state, 3,
					    __ATOMIC_RELEASE);
				}
			} else if (self_scan_sess && !self_scan_done && (sc == 3 ||
			    (self_scan_seq == 2u && nw_wifi_stats.scans > 0) ||
			    now_ms() >= self_scan_deadline)) {
				int timed_out = now_ms() >= self_scan_deadline &&
				    sc != 3;
				self_scan_done = 1;
				__atomic_store_n(&self_scan_state, 3, __ATOMIC_RELEASE);
				mark("self-scan-finish", (unsigned)self_scan_status,
				    nw_wifi_stats.scans);
				if (self_scan_status != 0 || timed_out) {
					ev_scan_done();
				}
			} else if (self_scan_sess && !join_busy && sc == 3 &&
			    __atomic_exchange_n(&self_scan_ui_req, 0, __ATOMIC_ACQ_REL)) {
				__atomic_store_n(&self_scan_state, 4, __ATOMIC_RELEASE);
				self_scan_done = 0;
				self_scan_retry_at = 0u;
				self_scan_retries = 0u;
				self_scan_deadline = now_ms() + 25000u;
				uint64_t gen = __atomic_load_n(&self_scan_gen,
				    __ATOMIC_ACQUIRE);
				int src = self_scan_send(NW_CONTROL_SCAN,
				    ++self_scan_seq, gen);
				mark("self-scan-ui-sent", self_scan_seq,
				    (unsigned)src);
				if (src != 0) {
					self_scan_status = src;
					__atomic_store_n(&self_scan_state, 3,
					    __ATOMIC_RELEASE);
				}
			}
			if (nw_wifi_stats.scans > net_last_scans) log_scan_results();
			if (wifi_net_cfg.reside_ms > 0 &&
			    now_ms() - ready_ms >= wifi_net_cfg.reside_ms) {
				int bss = nw_wifi_bss_count();
				mark("net-reside-done", nw_wifi_stats.scans,
				    (unsigned)(bss > 0 ? bss : 0));
				error = 0;
				break;
			}
		}
		if (!busy || ++busy_burst >= 16u) {
			busy_burst = 0;
			IOSleep(1);
		}
	}
	if (error) {
		dump_mhi_diag("loop-exit");
		log_fw_diag("loop-exit");
	}
stop:
	self_join_clear();
	if (self_scan_sess) {
		nw_wifi_control_detach(self_scan_sess);
		self_scan_sess = 0;
		__atomic_store_n(&self_scan_state, 0, __ATOMIC_RELEASE);
	}
	if (net_started) {
		net_set_events_op(NULL);
		net_started = 0;
	}
	ctl_host_transport = (struct marble_wifi_ctl_transport){0};
	mark("transport-stop", (unsigned)error, nw_wifi_stats.stage);
	if (started) nw_wifi_stop();
	wr(wifi.dbi, WIFI_MSI_EN, 0);
	command = rd(wifi.cfg, 4);
	if (command != UINT32_MAX) wr(wifi.cfg, 4, command & 0xfffbu);
	if (!blocked(NULL) || rd(wifi.dbi, WIFI_MSI_EN) != 0) error = EIO;
	mark("transport-retained", (unsigned)error, result.route.slot);
	return error;
early:
	release_unexposed();
	return error;
}
