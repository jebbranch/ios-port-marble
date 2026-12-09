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
#include <sys/stat.h>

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
 * The plugin now builds its own device class in +load.  Whether Metal loaded
 * our image at all is the one thing the kernel ring cannot tell us (no marker
 * is emitted by a bundle that never runs), so check it here, right after the
 * single MTLCreateSystemDefaultDevice call: if the class already exists at this
 * point, Metal loaded the bundle and the remaining question is the init; if it
 * does not, Metal matched the service and never loaded the image, which is a
 * different problem with a different fix.
 */
static void
probe_plugin_presence(const char *when)
{
	Class device_class = NSClassFromString(@"NativeAdrenoMetalDevice");
	Class metal_device_class = NSClassFromString(@"_MTLDevice");

	emit("marblemetalprobe: class after %s: NativeAdrenoMetalDevice=%p "
	    "subclass=%d super=%s\n", when, (__bridge void *)device_class,
	    (device_class && metal_device_class) ?
	    (int)[device_class isSubclassOfClass:metal_device_class] : -1,
	    device_class ? class_getName(class_getSuperclass(device_class)) : "-");
}

int
main(void)
{
	id<MTLDevice> device;
	id<MTLCommandQueue> queue;
	io_service_t accelerator;

	setvbuf(stdout, NULL, _IONBF, 0);
	marble_result = fopen("/tmp/marblemetal.txt", "w");
	emit("marblemetalprobe: start pid=%d\n", (int)getpid());

	/*
	 * The bridge loads Turnip by absolute path; if that path cannot be
	 * dlopen'd nothing downstream matters, and the bridge only reports the
	 * first three characters of its reason through the ring.  Ask the loader
	 * directly here, where the whole string fits.
	 */
	{
		static const char *const turnip =
		    "/System/Library/Extensions/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib";
		struct stat st;
		int exists = stat(turnip, &st) == 0;
		emit("marblemetalprobe: turnip exists=%d size=%lld mode=%o\n",
		    exists, exists ? (long long)st.st_size : 0LL,
		    exists ? (unsigned)(st.st_mode & 07777) : 0u);
		if (exists) {
			void *handle = dlopen(turnip, RTLD_NOW);
			if (handle) {
				emit("marblemetalprobe: turnip dlopen -> ok\n");
			{
				/* Which build is actually staged: the CI rebuild only changes a
				 * few instructions, so size alone cannot tell them apart. */
				FILE *f = fopen(turnip, "rb");
				unsigned long long h = 1469598103934665603ULL;
				unsigned char buf[65536];
				size_t got;
				while (f && (got = fread(buf, 1, sizeof(buf), f)) > 0) {
					for (size_t i = 0; i < got; i++) {
						h ^= buf[i];
						h *= 1099511628211ULL;
					}
				}
				if (f) fclose(f);
				emit("marblemetalprobe: turnip fnv1a=%016llx\n", h);
			}
			} else {
				const char *why = dlerror();
				emit("marblemetalprobe: turnip dlopen -> fail: %s\n",
				    why ? why : "(no dlerror)");
			}
		}
	}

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

	/*
	 * Ask the same dylib the bridge loads what a client actually sees for
	 * memory properties.  The Metal runtime's floor wants a host-visible type
	 * that is also HOST_CACHED, and the kernel-side evidence says the type
	 * table carries it, so the question is what this library reports.
	 */
	{
		typedef struct { unsigned sType; const void *pNext; const char *name;
		    unsigned version; const char *engine; unsigned engineVersion;
		    unsigned apiVersion; } AppInfo;
		typedef struct { unsigned sType; const void *pNext; unsigned flags;
		    const AppInfo *app; unsigned layerCount; const char *const *layers;
		    unsigned extCount; const char *const *exts; } InstanceCreateInfo;
		typedef struct { unsigned flags; unsigned heap; } MemType;
		typedef struct { unsigned count; MemType types[32];
		    unsigned heapCount; struct { unsigned long long size; unsigned flags; } heaps[16]; } MemProps;
		void *lib = dlopen("/System/Library/Extensions/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib", RTLD_NOW);
		if (!lib) {
			emit("marblemetalprobe: vk probe dlopen failed: %s\n", dlerror());
		} else {
			/* This is an ICD, not a loader: the entry points come from
			 * vk_icdGetInstanceProcAddr, the same way a loader asks for them. */
			typedef void *(*GetProc)(void *, const char *);
			GetProc icd = (GetProc)dlsym(lib, "vk_icdGetInstanceProcAddr");
			int (*create)(const InstanceCreateInfo *, const void *, void **) = 0;
			int (*devices)(void *, unsigned *, void **) = 0;
			void (*memprops)(void *, MemProps *) = 0;
			if (icd) {
				create = (int (*)(const InstanceCreateInfo *, const void *, void **))icd(0, "vkCreateInstance");
			}
			emit("marblemetalprobe: vk probe syms create=%d enum=%d mem=%d\n",
			    create != 0, devices != 0, memprops != 0);
			if (create) {
				AppInfo app = {0, 0, "probe", 1, "probe", 1, (1u << 22)};
				InstanceCreateInfo ci = {1, 0, 0, &app, 0, 0, 0, 0};
				void *inst = 0;
				int rc = create(&ci, 0, &inst);
				emit("marblemetalprobe: vkCreateInstance -> %d inst=%p\n", rc, inst);
				if (rc == 0 && inst) {
					/* Instance-level entry points only resolve with the instance. */
					devices = (int (*)(void *, unsigned *, void **))icd(inst, "vkEnumeratePhysicalDevices");
					memprops = (void (*)(void *, MemProps *))icd(inst, "vkGetPhysicalDeviceMemoryProperties");
					emit("marblemetalprobe: vk probe inst syms enum=%d mem=%d\n",
					    devices != 0, memprops != 0);
				}
				if (rc == 0 && inst && devices && memprops) {
					void *phys = 0;
					unsigned n = 1;
					int r2 = devices(inst, &n, &phys);
					emit("marblemetalprobe: vkEnumeratePhysicalDevices -> %d n=%u\n", r2, n);
					if (r2 == 0 && phys) {
						MemProps mp;
						memset(&mp, 0, sizeof(mp));
						memprops(phys, &mp);
						emit("marblemetalprobe: vkA types=%u heaps=%u\n",
						    mp.count, mp.heapCount);
						for (unsigned i = 0; i < mp.count && i < 8; i++) {
							emit("marblemetalprobe: vkA type %u flags=0x%x heap=%u\n",
							    i, mp.types[i].flags, mp.types[i].heap);
						}

						/* Probe A2: the 2-interface.  The runtime may read this one,
						 * and if it disagrees with v1 that is the whole story. */
						{
							typedef struct { unsigned sType; const void *pNext; MemProps props; } Props2;
							void (*mem2)(void *, Props2 *) =
							    (void (*)(void *, Props2 *))icd(inst, "vkGetPhysicalDeviceMemoryProperties2");
							emit("marblemetalprobe: vkA2 sym=%d\n", mem2 != 0);
							if (mem2) {
								Props2 p2;
								memset(&p2, 0, sizeof(p2));
								p2.sType = 1000059006u;
								mem2(phys, &p2);
								emit("marblemetalprobe: vkA2 types=%u heaps=%u\n",
								    p2.props.count, p2.props.heapCount);
								for (unsigned i = 0; i < p2.props.count && i < 8; i++) {
									emit("marblemetalprobe: vkA2 type %u flags=0x%x heap=%u\n",
									    i, p2.props.types[i].flags, p2.props.types[i].heap);
								}
							}
						}

						/* Probe C: after a VkDevice exists.  The runtime creates its
						 * device before it checks the floor on some paths, so the
						 * same query after creation is what it would see. */
						{
							typedef struct { unsigned sType; const void *pNext; unsigned flags;
							    unsigned family; unsigned count; const float *prio; } QueueInfo;
							typedef struct { unsigned sType; const void *pNext; unsigned flags;
							    unsigned queueCount; const QueueInfo *queues; unsigned layerCount;
							    const char *const *layers; unsigned extCount;
							    const char *const *exts; const void *features; } DeviceCreateInfo;
							int (*createDevice)(void *, const DeviceCreateInfo *, const void *, void **) =
							    (int (*)(void *, const DeviceCreateInfo *, const void *, void **))icd(inst, "vkCreateDevice");
							if (createDevice) {
								float prio = 1.0f;
								QueueInfo q = {2, 0, 0, 0, 1, &prio};
								DeviceCreateInfo dci = {3, 0, 0, 1, &q, 0, 0, 0, 0, 0};
								void *dev = 0;
								int rc3 = createDevice(phys, &dci, 0, &dev);
								emit("marblemetalprobe: vkC createDevice -> %d dev=%p\n", rc3, dev);
								MemProps mp3;
								memset(&mp3, 0, sizeof(mp3));
								memprops(phys, &mp3);
								for (unsigned i = 0; i < mp3.count && i < 8; i++) {
									emit("marblemetalprobe: vkC type %u flags=0x%x heap=%u\n",
									    i, mp3.types[i].flags, mp3.types[i].heap);
								}
							}
						}

						/* Probe B: a second instance built the way the runtime builds
						 * it (apiVersion 1.3, no extensions), to see whether the
						 * first instance's device is the odd one out. */
						{
							AppInfo app2 = {0, 0, "probe2", 1, "probe2", 1, (1u << 22) | (3u << 12)};
							InstanceCreateInfo ci2 = {1, 0, 0, &app2, 0, 0, 0, 0};
							void *inst2 = 0;
							int rc4 = create(&ci2, 0, &inst2);
							emit("marblemetalprobe: vkB createInstance -> %d inst=%p\n", rc4, inst2);
							if (rc4 == 0 && inst2) {
								int (*dev2)(void *, unsigned *, void **) =
								    (int (*)(void *, unsigned *, void **))icd(inst2, "vkEnumeratePhysicalDevices");
								void (*mem2)(void *, MemProps *) =
								    (void (*)(void *, MemProps *))icd(inst2, "vkGetPhysicalDeviceMemoryProperties");
								void *phys2 = 0;
								unsigned n2 = 1;
								if (dev2 && mem2 && dev2(inst2, &n2, &phys2) == 0 && phys2) {
									MemProps mb;
									memset(&mb, 0, sizeof(mb));
									mem2(phys2, &mb);
									emit("marblemetalprobe: vkB types=%u heaps=%u\n", mb.count, mb.heapCount);
									for (unsigned i = 0; i < mb.count && i < 8; i++) {
										emit("marblemetalprobe: vkB type %u flags=0x%x heap=%u\n",
										    i, mb.types[i].flags, mb.types[i].heap);
									}
								}
							}
						}
					}
				}
			}
		}
	}

	/*
	 * The bridge writes its full refusal sentence to this file (the ring only
	 * carries three characters of it).  Read it back now that the plugin has
	 * had its chance to run, and put it on the console where the log is.
	 */
	{
		static const char *const why_file = "/private/var/tmp/marble-bridge.txt";
		FILE *f = fopen(why_file, "r");
		if (!f) {
			emit("marblemetalprobe: bridge reason file: (absent)\n");
		} else {
			char line[512];
			size_t n = fread(line, 1, sizeof(line) - 1, f);
			line[n] = 0;
			for (size_t i = 0; i < n; i++) {
				if (line[i] == '\n') line[i] = ' ';
			}
			emit("marblemetalprobe: bridge reason: %s\n", line);
			fclose(f);
		}
	}

	/* Which side of the plugin step failed, in one line. */
	probe_plugin_presence("Metal's own discovery");

	if (device) {
		/* M0 is only interesting if the object behaves; report the identity
		 * part of the surface before asking for anything that would need a
		 * backend. */
		emit("marblemetalprobe:   registryID=%#llx unified=%d "
		    "maxBufferLength=%lu apple7=%d\n",
		    (unsigned long long)[device registryID],
		    (int)[device hasUnifiedMemory],
		    (unsigned long)[device maxBufferLength],
		    (int)[device supportsFamily:MTLGPUFamilyApple7]);
		/* The reference's shim header says SkyLight only composites with
		 * Metal when the first device reports an accelerator port; 0 means
		 * software compositing.  Print it so the ring answers that directly
		 * instead of by inference. */
		if ([device respondsToSelector:sel_registerName("acceleratorPort")]) {
			unsigned (*port_fn)(id, SEL) = (unsigned (*)(id, SEL))
			    objc_msgSend;

			emit("marblemetalprobe:   acceleratorPort=%#x\n",
			    port_fn(device, sel_registerName("acceleratorPort")));
		}
		queue = [device newCommandQueue];
		emit("marblemetalprobe: newCommandQueue -> %s (%s)\n",
		    queue ? "queue" : "nil",
		    queue ? class_getName(object_getClass(queue)) : "-");
	} else {
		emit("marblemetalprobe: bundle %s\n",
		    access("/System/Library/Extensions/AGXMetalA11.bundle/AGXMetalA11",
		    R_OK) == 0 ? "present" : "missing");
	}

	/* Why the device is nil, in the two steps Metal takes after the match.
	 * Harmless when Metal already loaded the bundle: -load is a no-op then. */
	probe_plugin();
	probe_plugin_presence("our own bundle load");

	if (accelerator) {
		IOObjectRelease(accelerator);
	}

	fflush(stdout);
	if (marble_result) {
		fclose(marble_result);
	}
	return 0;
}
