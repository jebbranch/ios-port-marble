// SPDX-License-Identifier: MIT
/*
 * The plugin's side of the metal2vulkan bridge.
 *
 * The bridge is a static library built by .github/workflows/metal-bridge.yml
 * (231 nmb_* entry points, see bridge/NativeMetalObjects.h).  It is linked in
 * only when the build has it: every symbol here is weak, so a plugin built
 * without the library still loads and still answers, it just reports that the
 * backend is absent.  That keeps one source tree building both ways - the
 * device-only stage we can boot today, and the backend stage that needs a
 * Vulkan driver underneath.
 *
 * Nothing in this file knows about Metal objects.  Its whole job is: try to open
 * a device, and say why not in a way that reaches the kernel ring, because that
 * is the only log this machine gives back.
 */
#include <stddef.h>
#include <stdio.h>
#include <string.h>

#include "NativeMetalObjects.h"

/* Weak: present only when the build linked libadreno_metal_bridge.a. */
extern NmbDevice *nmb_device_open(const char *loader, const char *cache)
    __attribute__((weak_import));
extern void nmb_device_release(NmbDevice *device) __attribute__((weak_import));
extern const char *nmb_last_error(void) __attribute__((weak_import));

/* The Vulkan loader the runtime asks for.  UniXNU's own entry point names
 * libvulkan.so.1 because it targets Android; on Darwin the Turnip build ships
 * libvulkan_freedreno.dylib, and the runtime accepts a path or a name the
 * dynamic loader can resolve. */
#ifndef MARBLE_VULKAN_LOADER
/* Staged beside the plugin by bsd/dev/marble_metal_install.c, from the
 * "libvulkan.bin" entry of the firmware blob.  Absolute on purpose: dyld's
 * search path on this system has nowhere a driver could be dropped into. */
#define MARBLE_VULKAN_LOADER \
	"/System/Library/Extensions/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib"
#endif

#ifndef MARBLE_SHADER_CACHE
#define MARBLE_SHADER_CACHE "/private/var/tmp/marble-metal-cache"
#endif

/*
 * Open the backend.  Returns 1 when a device came back, 0 otherwise, and always
 * fills error (when error_size allows) with something worth printing: the
 * reason the runtime refused, or the reason it was never linked.
 */
/* The opened device, so the Metal objects built on it can allocate through the
 * same backend.  One process opens one device; a second open returns the same
 * one instead of replacing it. */
static NmbDevice *gBridgeDevice;

NmbDevice *
marble_bridge_device(void)
{
	return gBridgeDevice;
}

int
marble_bridge_open(char *error, size_t error_size)
{
	NmbDevice *device;

	if (!error || error_size == 0) {
		return 0;
	}
	error[0] = '\0';
	if (!nmb_device_open) {
		snprintf(error, error_size, "bridge not linked");
		return 0;
	}
	device = nmb_device_open(MARBLE_VULKAN_LOADER, MARBLE_SHADER_CACHE);
	if (!device) {
		const char *why = nmb_last_error ? nmb_last_error() : NULL;
		FILE *log;

		snprintf(error, error_size, "%s", why && *why ? why : "open refused");
		/* The ring carries three characters at a time; the whole sentence goes
		 * here, on the root volume, where the offline HFS reader can reach it. */
		log = fopen("/private/var/tmp/marble-bridge.txt", "w");
		if (log) {
			fprintf(log, "%s\n", error);
			fclose(log);
		}
		return 0;
	}
	/* The device is the backend; the Metal objects built on it come next. */
	gBridgeDevice = device;
	snprintf(error, error_size, "opened");
	return 1;
}

/* Whether the build had the library at all, for a marker without opening. */
int
marble_bridge_linked(void)
{
	return nmb_device_open != NULL;
}

/*
 * The ring records one 32-bit open type, not a string, so the marker carries the
 * first three characters of the reason as ASCII: 0x4d03627269 reads as "bri"
 * (bridge not linked), "lib" (the loader would not load) and so on.  Three
 * characters separate the failures this stage can have; the full text goes to
 * os_log for the case where that survives.
 */
unsigned
marble_bridge_error_tag(const char *text)
{
	unsigned a = 0, b = 0, c = 0;

	if (text && text[0]) {
		a = (unsigned char)text[0];
		if (text[1]) {
			b = (unsigned char)text[1];
			if (text[2]) {
				c = (unsigned char)text[2];
			}
		}
	}
	return (a << 16) | (b << 8) | c;
}
