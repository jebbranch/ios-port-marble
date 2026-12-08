// SPDX-License-Identifier: MIT
/*
 * Marble Metal plugin - stage 1.
 *
 * Metal's accelerator discovery on this OS is:
 *
 *     IOServiceMatching("IOAcceleratorES")
 *       -> read the service's MetalPluginName property
 *       -> load /System/Library/Extensions/<name>.bundle
 *       -> instantiate its principal class with -initWithAcceleratorPort:
 *
 * The kernel side publishes exactly such a service (NativeAdrenoAccelerator,
 * with IOClass = "IOAcceleratorES" as a property, since the name is also a
 * kernel symbol and cannot be used as a new class).  This bundle exists so the
 * discovery has something to load and so we can observe, in one boot, how far
 * it gets: does Metal find the service, read the property, load us, and hand
 * us a port?
 *
 * Stage 1 deliberately returns nil: no device is registered, so the original
 * software rendering keeps working.  Everything below only records evidence,
 * which is what the next round needs.
 */
#import <Foundation/Foundation.h>
#import <IOKit/IOKitLib.h>
#include <os/log.h>

static os_log_t
marble_log(void)
{
	static os_log_t log;
	if (!log) {
		log = os_log_create("com.marble.metal", "plugin");
	}
	return log;
}

@interface NativeAdrenoMetalDevice : NSObject
- (instancetype)initWithAcceleratorPort:(io_service_t)port;
@end

@implementation NativeAdrenoMetalDevice

- (instancetype)initWithAcceleratorPort:(io_service_t)port
{
	io_registry_entry_t entry = (io_registry_entry_t)port;
	io_connect_t connection = IO_OBJECT_NULL;
	CFTypeRef ioClass = NULL;
	CFTypeRef pluginName = NULL;
	kern_return_t kr;

	os_log(marble_log(), "stage1: loaded, accelerator port %#x", (unsigned)port);

	/* What did Metal actually match?  These two properties are the contract
	 * between the service and this bundle; reading them from inside the
	 * plugin proves which values the discovery saw. */
	ioClass = IORegistryEntryCreateCFProperty(entry, CFSTR("IOClass"),
	    kCFAllocatorDefault, 0);
	pluginName = IORegistryEntryCreateCFProperty(entry, CFSTR("MetalPluginName"),
	    kCFAllocatorDefault, 0);
	if (ioClass) {
		char text[64] = {0};
		CFStringGetCString(ioClass, text, sizeof(text), kCFStringEncodingUTF8);
		os_log(marble_log(), "stage1: service IOClass = %{public}s", text);
		CFRelease(ioClass);
	}
	if (pluginName) {
		char text[64] = {0};
		CFStringGetCString(pluginName, text, sizeof(text), kCFStringEncodingUTF8);
		os_log(marble_log(), "stage1: service MetalPluginName = %{public}s", text);
		CFRelease(pluginName);
	}

	/* Open it.  This is the call that reaches NativeAdrenoAccelerator::
	 * newUserClient; seeing it in the kernel log means the whole discovery
	 * chain worked and the next round can start on the ABI. */
	kr = IOServiceOpen(port, mach_task_self(), 0, &connection);
	os_log(marble_log(), "stage1: IOServiceOpen -> %#x, connection %#x",
	    kr, (unsigned)connection);
	if (kr == KERN_SUCCESS) {
		IOServiceClose(connection);
	}

	/* Stage 1 registers no device; the system keeps software rendering.
	 * Under ARC the init's +1 is handed back by returning nil, which the
	 * caller treats as "this plugin declined". */
	return nil;
}

@end
