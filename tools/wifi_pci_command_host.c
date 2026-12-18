/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include "../vendor/foxlinne-wifi/xnu/marble_wifi_pci_guard.h"

#include <stdio.h>

struct fake_pci {
	uint32_t command;
	unsigned writes;
	uint16_t written;
	int fail_write;
	int ignore_write;
};

static int
fake_read(void *arg, uint32_t *value)
{
	struct fake_pci *pci = arg;
	*value = pci->command;
	return 0;
}

static int
fake_write16(void *arg, uint16_t value)
{
	struct fake_pci *pci = arg;
	++pci->writes;
	pci->written = value;
	if (pci->fail_write) return EIO;
	if (!pci->ignore_write)
		pci->command = (pci->command & 0xffff0000u) | value;
	return 0;
}

static int
check(int condition, const char *name)
{
	if (!condition) {
		fprintf(stderr, "FAIL: %s\n", name);
		return 1;
	}
	printf("PASS: %s\n", name);
	return 0;
}

int
main(void)
{
	struct fake_pci pci = {0};
	struct marble_wifi_pci_guard_io io = {
		.arg = &pci, .read_command = fake_read,
		.write_command16 = fake_write16,
	};
	uint32_t before, after;
	unsigned action;
	int failed = 0;
	int error;

	pci.command = 0xa5a50002u;
	error = marble_wifi_pci_command_guard(&io, &before, &after, &action);
	failed |= check(error == 0 && before == pci.command &&
	    after == pci.command && action == MARBLE_WIFI_PCI_GUARD_STABLE &&
	    pci.writes == 0, "stable memory decode passes without a write");

	pci = (struct fake_pci){.command = 0xa5a50000u};
	error = marble_wifi_pci_command_guard(&io, &before, &after, &action);
	failed |= check(error == 0 && before == 0xa5a50000u &&
	    after == 0xa5a50002u && pci.command == 0xa5a50002u &&
	    pci.writes == 1 && pci.written == 2u &&
	    action == MARBLE_WIFI_PCI_GUARD_MEMORY_RESTORED,
	    "memory decode is restored while BME remains clear");

	pci = (struct fake_pci){.command = 0xa5a50006u};
	error = marble_wifi_pci_command_guard(&io, &before, &after, &action);
	failed |= check(error == EBUSY && before == pci.command &&
	    after == pci.command && pci.writes == 0 &&
	    action == MARBLE_WIFI_PCI_GUARD_MASTER_ACTIVE,
	    "unexpected BME is refused without clearing or continuing");

	pci = (struct fake_pci){.command = UINT32_MAX};
	error = marble_wifi_pci_command_guard(&io, &before, &after, &action);
	failed |= check(error == EIO && before == UINT32_MAX &&
	    pci.writes == 0 && action == MARBLE_WIFI_PCI_GUARD_READ_FAILED,
	    "all-ones config read fails closed");

	pci = (struct fake_pci){.command = 0};
	pci.fail_write = 1;
	error = marble_wifi_pci_command_guard(&io, &before, &after, &action);
	failed |= check(error == EIO && pci.writes == 1 &&
	    action == MARBLE_WIFI_PCI_GUARD_WRITE_FAILED,
	    "failed 16-bit command write fails closed");

	pci = (struct fake_pci){.command = 0, .ignore_write = 1};
	error = marble_wifi_pci_command_guard(&io, &before, &after, &action);
	failed |= check(error == EBUSY && pci.writes == 1 &&
	    action == MARBLE_WIFI_PCI_GUARD_VERIFY_FAILED,
	    "memory decode readback mismatch fails closed");
	return failed ? 1 : 0;
}
