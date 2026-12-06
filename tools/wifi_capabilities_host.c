/* Exercise the production capability walker without starting the driver.
 * Config bytes are fixtures; every rejection must persist its exact reason.
 * Both 32-bit (QCA6490 hardware: 0x010a7005) and 64-bit MSI are accepted. */
#define marble_wifi_runtime_configure wifi_runtime_cfg_not_called
#define marble_wifi_runtime_set_net wifi_runtime_net_not_called
#define marble_wifi_runtime_start wifi_runtime_not_called
#define marble_log_append capability_log_append
#define marble_log_sync capability_log_sync
#include "marble_wifi_runtime.c"
#undef marble_wifi_runtime_start
#undef marble_wifi_runtime_set_net
#undef marble_wifi_runtime_configure
#undef marble_log_append
#undef marble_log_sync

#include <assert.h>

static uint32_t config[256 / 4], before[256 / 4];
static char output[8192];
static size_t output_bytes;
static unsigned syncs, cases;

void
capability_log_append(const char *text, int bytes)
{
	assert(bytes > 0 && bytes < 240);
	assert(output_bytes + (size_t)bytes < sizeof(output));
	memcpy(output + output_bytes, text, (size_t)bytes);
	output_bytes += (size_t)bytes;
	output[output_bytes] = 0;
}

void
capability_log_sync(void)
{
	assert(strstr(output, "MARBLE WIFI CAPS: reject="));
	syncs++;
}

static void
reset(void)
{
	memset(&wifi, 0, sizeof(wifi));
	memset(config, 0, sizeof(config));
	memset(output, 0, sizeof(output));
	output_bytes = syncs = 0;
	wifi.cfg = (uintptr_t)config;
	/* Independent fixture: MSI @0x50 -> PCIe @0x70, 64-bit, one vector. */
	config[0x34 / 4] = 0x50;
	config[0x50 / 4] = 0x00807005;
	config[0x70 / 4] = 0x00000010;
}

static void
check(int error, const char *witness, int msi_present)
{
	memcpy(before, config, sizeof(config));
	assert(capabilities() == error);
	assert(!memcmp(before, config, sizeof(config))); /* No config writes. */
	assert(!!strstr(output, "MARBLE WIFI RUNTIME: msi-cap") == msi_present);
	if (error) {
		assert(syncs == 1);
		assert(strstr(output, witness));
	} else {
		assert(!syncs && !strstr(output, "reject="));
		assert(wifi.msi == 0x50 && wifi.pcie == 0x70);
	}
	cases++;
}

int
main(void)
{
	reset();
	check(0, NULL, 1);
	assert(wifi.msi_mmc == 0); /* One-vector capability remains accepted. */
	reset();
	config[0x50 / 4] = 0x008a7005;
	check(0, NULL, 1);
	assert(wifi.msi_mmc == 5); /* Full 32-vector capability. */
	reset();
	config[0x34 / 4] = 0x70;
	config[0x70 / 4] = 0x5010;
	config[0x50 / 4] = 0x00800005;
	check(0, NULL, 1); /* PCIe preceding MSI. */

	reset();
	config[0x50 / 4] = 0x7005;
	check(0, NULL, 1);
	assert(wifi.msi_mmc == 0); /* 32-bit one-vector MSI capability. */
	reset();
	config[0x50 / 4] = 0x010a7005;
	check(0, NULL, 1);
	assert(wifi.msi_mmc == 5); /* Observed QCA6490 32-bit 32-vector + PVM. */
	reset();
	config[0x34 / 4] = 0xf4;
	config[0xf4 / 4] = 0x00800005;
	check(ENOTSUP, "reject=msi-offset offset=0xf4 raw=0x800005", 0);
	reset();
	config[0x50 / 4] = 0x00806005;
	config[0x60 / 4] = 0x00807005;
	check(ENOTSUP, "reject=msi-duplicate offset=0x60 raw=0x807005", 1);
	reset();
	config[0x70 / 4] = 0x8010;
	config[0x80 / 4] = 0x10;
	check(EIO, "reject=pcie-duplicate offset=0x80 raw=0x10", 1);
	reset();
	config[0x50 / 4] = 0x0080f005;
	config[0xf0 / 4] = 0x10;
	check(EIO, "reject=pcie-offset offset=0xf0 raw=0x10", 1);

	reset();
	config[0x34 / 4] = 0x20;
	check(EIO, "reject=pointer offset=0x20 raw=0x20", 0);
	reset();
	config[0x34 / 4] = 0xff;
	check(EIO, "reject=pointer offset=0xff raw=0xff", 0);
	reset();
	config[0x50 / 4] = 0x00807305;
	check(EIO, "reject=pointer offset=0x73 raw=0x807305", 1);
	reset();
	config[0x70 / 4] = 0x5010;
	check(EIO, "reject=cycle offset=0x50 raw=0x5010", 1);
	reset();
	config[0x50 / 4] = UINT32_MAX;
	check(EIO, "reject=read-all-ones offset=0x50 raw=0xffffffff", 0);
	reset();
	config[0x34 / 4] = 0;
	check(ENXIO, "reject=msi-missing offset=0 raw=0", 0);
	reset();
	config[0x50 / 4] = 0x7001; /* Unknown capability is traversed. */
	check(ENXIO, "reject=msi-missing offset=0 raw=0x10", 0);
	reset();
	config[0x50 / 4] = 0x00800005;
	check(ENXIO, "reject=pcie-missing offset=0 raw=0x800005", 1);
	printf("PASS: %u production capability-walker cases; exact rejection, raw value, sync and unchanged config\n", cases);
	return 0;
}
