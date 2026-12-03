#ifndef SWEET_WIFI_FIRMWARE_H
#define SWEET_WIFI_FIRMWARE_H

#include <stddef.h>

size_t sweet_wifi_firmware_inventory(void);
int sweet_wifi_firmware_get(const char *path, const uint8_t **data, size_t *size);
void sweet_wifi_firmware_set_blob(const void *blob, size_t size);

#endif
