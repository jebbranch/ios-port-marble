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
#include <dlfcn.h>
#include <mach/mach.h>
#import <objc/message.h>
#import <objc/runtime.h>
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <unistd.h>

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

static io_service_t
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
	}
	return service;
}

/*
 * The first thing _MTLRegisterDevices does on 20H392 is IOMasterPort
 * (mach_task_self, &master); on iOS that symbol is unavailable to clients, so
 * the equivalent state is whether the master port / bootstrap is reachable.
 * A nil MTLCreateSystemDefaultDevice with no matching traffic is most likely
 * this gate failing before Metal ever issues a match.  Print the bootstrap and
 * master-port state so a nil result is attributable to bootstrap instead of to
 * the plugin.
 */
static void
probe_master_port(void)
{
	mach_port_t bootstrap = MACH_PORT_NULL;
	kern_return_t kr;

	kr = task_get_bootstrap_port(mach_task_self(), &bootstrap);
	emit("marblemetalprobe: task_get_bootstrap_port -> %#x bootstrap=%#x "
	    "mainPortDefault=%#x\n",
	    (unsigned)kr, (unsigned)bootstrap, (unsigned)kIOMainPortDefault);
}

/*
 * boot230 showed Metal matching IOAcceleratorES and then returning nil without
 * ever opening a user client, so the rejection is in the plugin step of
 * _MTLRegisterDevices.  Two things can fail there and the log cannot tell them
 * apart: the bundle does not load, or it loads and its principal class fails
 * Metal's isSubclassOfClass:_MTLDevice check.  Do both steps by hand, from a
 * process whose stdout reaches the console, and print the reason each one
 * gives.  Loading our own class is harmless: it is an NSObject subclass that
 * only records properties when instantiated.
 */
static void
probe_plugin(void)
{
	static const char *binary =
	    "/System/Library/Extensions/NativeAdrenoMetal.bundle/NativeAdrenoMetal";
	NSBundle *bundle;
	NSError *error = nil;
	Class device_class, metal_device_class;
	BOOL loaded;
	void *handle;

	bundle = [NSBundle bundleWithPath:
	    @"/System/Library/Extensions/NativeAdrenoMetal.bundle"];
	emit("marblemetalprobe: plugin bundle %s principal=%s\n",
	    bundle ? "found" : "missing",
	    bundle ? [[bundle objectForInfoDictionaryKey:@"NSPrincipalClass"]
	    UTF8String] : "-");

	loaded = bundle ? [bundle loadAndReturnError:&error] : NO;
	emit("marblemetalprobe: [bundle load] -> %s%s%s\n",
	    loaded ? "ok" : "failed",
	    error ? " : " : "",
	    error ? [[error localizedDescription] UTF8String] : "");

	/* dlopen after -load is a no-op when it already succeeded, and is the only
	 * way to get a dyld error string when -load failed. */
	handle = dlopen(binary, RTLD_NOW);
	emit("marblemetalprobe: dlopen -> %s%s%s\n",
	    handle ? "ok" : "failed",
	    handle ? "" : " : ",
	    handle ? "" : (dlerror() ? dlerror() : "?"));

	device_class = NSClassFromString(@"NativeAdrenoMetalDevice");
	metal_device_class = NSClassFromString(@"_MTLDevice");
	emit("marblemetalprobe: class NativeAdrenoMetalDevice=%p _MTLDevice=%p "
	    "subclass=%d super=%s\n",
	    (__bridge void *)device_class, (__bridge void *)metal_device_class,
	    (device_class && metal_device_class) ?
	    (int)[device_class isSubclassOfClass:metal_device_class] : -1,
	    device_class ? class_getName(class_getSuperclass(device_class)) : "-");
}

/*
 * boot231 left one question: our class is not an _MTLDevice subclass, so Metal
 * skips us at isSubclassOfClass:.  _MTLDevice has no public header, so the only
 * way to satisfy that check is to build the subclass at runtime with
 * objc_allocateClassPair.  Before rewriting the plugin around that, find out
 * here whether the idea holds: can a subclass of _MTLDevice be created, and does
 * its -initWithAcceleratorPort: accept our service?  The connection is opened
 * with the same type Metal uses (1 | 0x800 << 16), so the kernel side is
 * exercised too.  A crash here is a result, not a bug: the probe's log simply
 * stops at the step that killed it.
 */
static void
probe_mtl_device(io_service_t service)
{
	Class mtl = NSClassFromString(@"_MTLDevice");
	Class dyn = Nil;
	id object = nil;
	io_connect_t connection = IO_OBJECT_NULL;
	kern_return_t kr;

	dyn = objc_allocateClassPair(mtl, "MarbleProbeDevice", 0);
	emit("marblemetalprobe: allocateClassPair(_MTLDevice) -> %p subclass=%d\n",
	    (__bridge void *)dyn, dyn ? (int)[dyn isSubclassOfClass:mtl] : -1);
	if (dyn) {
		objc_registerClassPair(dyn);
		emit("marblemetalprobe:   instanceSize=%zu sizeOf _MTLDevice=%zu "
		    "hasInit=%d\n",
		    class_getInstanceSize(dyn), class_getInstanceSize(mtl),
		    (int)class_respondsToSelector(dyn,
		    sel_registerName("initWithAcceleratorPort:")));
	}

	if (service) {
		kr = IOServiceOpen(service, mach_task_self(), 0x08000001,
		    &connection);
		emit("marblemetalprobe: IOServiceOpen(type 0x8000001) -> %#x "
		    "conn=%#x\n", kr, (unsigned)connection);
	}

	if (!dyn) {
		return;
	}
	@try {
		object = ((id (*)(id, SEL, io_service_t))objc_msgSend)(
		    [dyn alloc], sel_registerName("initWithAcceleratorPort:"),
		    service);
		emit("marblemetalprobe: -initWithAcceleratorPort: -> %p (%s)\n",
		    (__bridge void *)object, object ? class_getName(object_getClass(
		    object)) : "nil");
	} @catch (NSException *exception) {
		emit("marblemetalprobe: -initWithAcceleratorPort: raised %s: %s\n",
		    [[exception name] UTF8String],
		    [[exception reason] UTF8String]);
	}
}

int
main(void)
{
	id<MTLDevice> device;
	io_service_t accelerator;

	setvbuf(stdout, NULL, _IONBF, 0);
	marble_result = fopen("/tmp/marblemetal.txt", "w");
	emit("marblemetalprobe: start pid=%d\n", (int)getpid());

	/* Master port first: it gates everything Metal does. */
	probe_master_port();

	/* Own class name first: if this one also fails, the service is not in the
	 * registry at all, and the discovery names are irrelevant. */
	probe_service("NativeAdrenoAccelerator");
	accelerator = probe_service("IOAcceleratorES");
	probe_service("IOAccelerator");
	probe_service("IOGPU");
	probe_service("IOService");

	/*
	 * Metal registers devices under dispatch_once: the first call does the
	 * discovery and caches the (possibly empty) result, so calling again in
	 * the same process - with or without a sleep - never re-scans the
	 * registry.  One call per fresh process is the only meaningful probe.
	 */
	device = MTLCreateSystemDefaultDevice();
	emit("marblemetalprobe: MTLCreateSystemDefaultDevice -> %s name=%s\n",
	    device ? "device" : "nil",
	    device ? [[device name] UTF8String] : "-");
	if (!device) {
		emit("marblemetalprobe: bundle %s\n",
		    access("/System/Library/Extensions/AGXMetalA11.bundle/AGXMetalA11",
		    R_OK) == 0 ? "present" : "missing");
	}

	/* Why the device is nil, in the two steps Metal takes after the match. */
	probe_plugin();

	/* And whether a runtime _MTLDevice subclass is a way past that check. */
	probe_mtl_device(accelerator);
	if (accelerator) {
		IOObjectRelease(accelerator);
	}

	fflush(stdout);
	if (marble_result) {
		fclose(marble_result);
	}
	return 0;
}
