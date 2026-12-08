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
#include <stdarg.h>
#include <stdlib.h>

static FILE *marble_result;

/* Console is the stream this machine records; the file survives a truncated
 * console, so every line goes to both. */
static void
emit(const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	if (marble_result) {
		va_start(ap, fmt);
		vfprintf(marble_result, fmt, ap);
		va_end(ap);
		fflush(marble_result);
	}
}

static void
probe_service(const char *name)
{
	io_service_t service;

	service = IOServiceGetMatchingService(kIOMainPortDefault,
	    IOServiceMatching(name));
	emit("marblemetalprobe: match %-18s -> %#x\n", name, (unsigned)service);
	if (service) {
		CFTypeRef plugin = IORegistryEntryCreateCFProperty(service,
		    CFSTR("MetalPluginName"), kCFAllocatorDefault, 0);
		if (plugin) {
			char text[64] = {0};
			CFStringGetCString((CFStringRef)plugin, text, sizeof(text),
			    kCFStringEncodingUTF8);
			emit("marblemetalprobe:   MetalPluginName = %s\n", text);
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
	marble_result = fopen("/tmp/marblemetal.txt", "w");
	emit("marblemetalprobe: start pid=%d\n", (int)getpid());

	/* Own class name first: if this one also fails, the service is not in the
	 * registry at all, and the discovery names are irrelevant. */
	probe_service("NativeAdrenoAccelerator");
	probe_service("IOAcceleratorES");
	probe_service("IOAccelerator");
	probe_service("IOGPU");
	probe_service("IOService");

	/* Metal may need more of the system up than the shim's first second, so
	 * ask again later instead of concluding from the earliest attempt. */
	for (int attempt = 0; attempt < 3; attempt++) {
		if (attempt) {
			sleep(20);
		}
		device = MTLCreateSystemDefaultDevice();
		emit("marblemetalprobe: attempt %d -> %s name=%s\n", attempt,
		    device ? "device" : "nil",
		    device ? [[device name] UTF8String] : "-");
		if (device) {
			break;
		}
		if (attempt == 0) {
			emit("marblemetalprobe: bundle %s\n",
			    access("/System/Library/Extensions/AGXMetalA11.bundle/AGXMetalA11",
			    R_OK) == 0 ? "present" : "missing");
		}
	}
	/* Report the registry ID rather than a pointer: ARC forbids casting the
	 * object out, and the ID is what a reader can correlate with IORegistry. */

	fflush(stdout);
	if (marble_result) {
		fclose(marble_result);
	}
	return 0;
}
