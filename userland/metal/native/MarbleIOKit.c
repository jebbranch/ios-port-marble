// SPDX-License-Identifier: MIT
// Direct arm64 IOKit calls for 20H392. No arm64e PAC rewriting or shared
// last-connection globals. Diagnostics go to the existing console stream.
#include <IOKit/IOKitLib.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

int nm_ios_IOServiceOpen(uint32_t service, uint32_t task, uint32_t type, uint32_t *connection)
{
    return IOServiceOpen(service, task, type, connection);
}

int nm_ios_IOServiceClose(uint32_t connection)
{
    return IOServiceClose(connection);
}

int nm_ios_IOConnectCallStructMethod(uint32_t connection, uint32_t selector, const void *input,
                                   size_t count, void *output, size_t *size)
{
    // Defense against accidentally linking a differently configured v2 archive.
    // Headers are NTNL + method, followed by the method's fixed wire record.
    uint32_t header[2];
    if (!input || count < sizeof(header)) return kIOReturnBadArgument;
    memcpy(header, input, sizeof(header));
    if (header[0] != 0x4e544e4cu) return kIOReturnBadArgument;
    if (header[1] != UINT32_MAX && (header[1] < 1 || header[1] > 18)) return kIOReturnUnsupported;
    if (header[1] == 5) {
        uint32_t reserved;
        if (count != sizeof(header) + 3104) return kIOReturnBadArgument;
        memcpy(&reserved, (const uint8_t *)input + sizeof(header) + 4, sizeof(reserved));
        if (reserved) return kIOReturnBadArgument;
    }
    return IOConnectCallStructMethod(connection, selector, input, count, output, size);
}

int nm_ios_IOConnectMapMemory64(uint32_t connection, uint32_t token, uint32_t task,
                              mach_vm_address_t *address, mach_vm_size_t *size, uint32_t options)
{
    return IOConnectMapMemory64(connection, token, task, address, size, options);
}

int nm_ios_IOConnectUnmapMemory64(uint32_t connection, uint32_t token, uint32_t task,
                                mach_vm_address_t address)
{
    return IOConnectUnmapMemory64(connection, token, task, address);
}

void nm_ios_log_error_row(const char *msg)
{
    if (msg) fprintf(stderr, "MARBLE NMV2: driver %.170s\n", msg);
}

void nm_ios_report_metadata(const char *msg)
{
    if (msg) fprintf(stderr, "MARBLE NMV2: shader %.170s\n", msg);
}
