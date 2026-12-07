// SPDX-License-Identifier: MIT
/*
 * Ask Metal for a device, and look up the accelerator service by both names.
 *
 * Nothing in this system currently creates an MTLDevice - the UI runs on
 * software rendering - so Metal's accelerator discovery never runs and the
 * plugin bundle is never loaded.  This probe forces that path once per boot
 * and prints, for each step, what it got:
 *
 *   - IOServiceGetMatchingService for IOAcceleratorES and IOAccelerator, which
 *     is exactly the match Metal performs before reading MetalPluginName;
 *   - MTLCreateSystemDefaultDevice, which drives the plugin load and the
 *     -initWithAcceleratorPort: call in NativeAdrenoMetal.bundle.
 *
 * Started once by the launchd_cache_loader shim before the wpa supervisor
 * loop, so its output lands on the boot console next to the kernel log.
 */
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOKit/IOKitLib.h>
#include <stdio.h>
#include <stdlib.h>

static void
probe_service(const char *name)
{
	io_service_t service;

	service = IOServiceGetMatchingService(kIOMainPortDefault,
	    IOServiceMatching(name));
	printf("marblemetalprobe: match %-18s -> %#x\n", name, (unsigned)service);
	if (service) {
		CFTypeRef plugin = IORegistryEntryCreateCFProperty(service,
		    CFSTR("MetalPluginName"), kCFAllocatorDefault, 0);
		if (plugin) {
			char text[64] = {0};
			CFStringGetCString((CFStringRef)plugin, text, sizeof(text),
			    kCFStringEncodingUTF8);
			printf("marblemetalprobe:   MetalPluginName = %s\n", text);
			CFRelease(plugin);
		}
		IOObjectRelease(service);
	}
}

int
main(void)
{
	id<MTLDevice> device;

	setvbuf(stdout, NULL, _IONBF, 0);
	/* Console output is the primary channel; the file is a fallback for a
	 * boot whose console is truncated early. */
	(void)freopen("/tmp/marblemetal.txt", "w", stdout);
	printf("marblemetalprobe: start pid=%d\n", (int)getpid());

	probe_service("IOAcceleratorES");
	probe_service("IOAccelerator");

	fflush(stdout);
	device = MTLCreateSystemDefaultDevice();
	/* Report the registry ID rather than a pointer: ARC forbids casting the
	 * object out, and the ID is what a reader can correlate with IORegistry. */
	printf("marblemetalprobe: MTLCreateSystemDefaultDevice -> %s name=%s reg=%llu\n",
	    device ? "device" : "nil",
	    device ? [[device name] UTF8String] : "-",
	    device ? (unsigned long long)[device registryID] : 0ULL);

	fflush(stdout);
	return 0;
}
