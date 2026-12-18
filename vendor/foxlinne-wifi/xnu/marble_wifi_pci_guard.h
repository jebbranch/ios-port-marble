/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#ifndef MARBLE_WIFI_PCI_GUARD_H
#define MARBLE_WIFI_PCI_GUARD_H

#include <errno.h>
#include <stdint.h>

#define MARBLE_WIFI_PCI_COMMAND_MEMORY 0x2u
#define MARBLE_WIFI_PCI_COMMAND_MASTER 0x4u

enum marble_wifi_pci_guard_action {
	MARBLE_WIFI_PCI_GUARD_STABLE = 0,
	MARBLE_WIFI_PCI_GUARD_MEMORY_RESTORED,
	MARBLE_WIFI_PCI_GUARD_MASTER_ACTIVE,
	MARBLE_WIFI_PCI_GUARD_READ_FAILED,
	MARBLE_WIFI_PCI_GUARD_WRITE_FAILED,
	MARBLE_WIFI_PCI_GUARD_VERIFY_FAILED,
};

struct marble_wifi_pci_guard_io {
	void *arg;
	int (*read_command)(void *, uint32_t *);
	/* PCI Command is a 16-bit field adjacent to W1C PCI Status. */
	int (*write_command16)(void *, uint16_t);
};

/*
 * Keep Memory Space Enable asserted while refusing to grant Bus Master
 * Enable. If BME is already active, do not clear it and continue: preserve the
 * failure-closed owner boundary and report EBUSY to the caller.
 */
static inline int
marble_wifi_pci_command_guard(const struct marble_wifi_pci_guard_io *io,
    uint32_t *before, uint32_t *after, unsigned *action)
{
	uint32_t command = UINT32_MAX;
	uint32_t verify = UINT32_MAX;
	unsigned result_action = MARBLE_WIFI_PCI_GUARD_READ_FAILED;
	int error = EIO;

	if (before) *before = UINT32_MAX;
	if (after) *after = UINT32_MAX;
	if (action) *action = result_action;
	if (!io || !io->read_command || !io->write_command16) return EINVAL;
	if (io->read_command(io->arg, &command) || command == UINT32_MAX)
		goto done;
	if (before) *before = command;
	if (after) *after = command;
	if (command & MARBLE_WIFI_PCI_COMMAND_MASTER) {
		result_action = MARBLE_WIFI_PCI_GUARD_MASTER_ACTIVE;
		error = EBUSY;
		goto done;
	}
	if (command & MARBLE_WIFI_PCI_COMMAND_MEMORY) {
		result_action = MARBLE_WIFI_PCI_GUARD_STABLE;
		error = 0;
		goto done;
	}

	result_action = MARBLE_WIFI_PCI_GUARD_WRITE_FAILED;
	if (io->write_command16(io->arg,
	    (uint16_t)command | MARBLE_WIFI_PCI_COMMAND_MEMORY))
		goto done;
	result_action = MARBLE_WIFI_PCI_GUARD_VERIFY_FAILED;
	if (io->read_command(io->arg, &verify) || verify == UINT32_MAX)
		goto done;
	if (after) *after = verify;
	if ((verify & (MARBLE_WIFI_PCI_COMMAND_MEMORY |
	    MARBLE_WIFI_PCI_COMMAND_MASTER)) != MARBLE_WIFI_PCI_COMMAND_MEMORY) {
		result_action = (verify & MARBLE_WIFI_PCI_COMMAND_MASTER) ?
		    MARBLE_WIFI_PCI_GUARD_MASTER_ACTIVE :
		    MARBLE_WIFI_PCI_GUARD_VERIFY_FAILED;
		error = EBUSY;
		goto done;
	}
	result_action = MARBLE_WIFI_PCI_GUARD_MEMORY_RESTORED;
	error = 0;

done:
	if (action) *action = result_action;
	return error;
}

#endif
