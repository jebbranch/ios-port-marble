// SPDX-License-Identifier: MIT
/*
 * Marble Metal plugin - stage 3: the device, and a shell queue behind it.
 *
 * boot235 got M0: Metal accepted our device and MTLCreateSystemDefaultDevice
 * returned it.  boot236 then crashed inside backboardd right after the queue
 * came back, because the queue was a subclass of _MTLCommandQueue and therefore
 * inherited sixty methods that read state Apple's real -init would have built.
 *
 * The reference implementation (AdrenoMetal, refs/upstream-20261205) makes the
 * split explicit, and this file follows it:
 *
 *   - only the DEVICE must be an _MTLDevice subclass, because _MTLAddDevice
 *     asserts it;
 *   - everything else is a plain NSObject that conforms to the public protocol
 *     (NBQueue : NBObject), so no Apple code ever runs on a half-built object.
 *
 * On top of that this stage answers -acceleratorPort, which the reference's
 * IOGPUMetalDeviceShim.h calls out: SkyLight composites with Metal only when the
 * first device reports a port, otherwise it falls back to CompositorSW.
 *
 * Nothing here renders.  The marker types in the ring say how deep CoreAnimation
 * got, which is the API surface a real backend (metal2vulkan) would have to fill.
 */
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOKit/IOKitLib.h>
#import <objc/runtime.h>
#include <dispatch/dispatch.h>
#include <mach/mach.h>
#include <os/log.h>
#include <string.h>

/* The metal2vulkan bridge, when this build linked it (see bridge/). */
#include "NativeMetalObjects.h"
#include <dlfcn.h>
#include <sys/stat.h>
#include <stdio.h>
int marble_bridge_open(char *error, size_t error_size);
NmbDevice *marble_bridge_device(void);
int marble_bridge_linked(void);
static void *marble_ivar(id self, const char *name);
static void marble_set_ivar(id self, const char *name, void *value);
unsigned marble_bridge_error_tag(const char *text);

/*
 * Marker types.  newUserClient logs the full 32-bit open type before it decides
 * anything, so an open with a marker type is a log line in the ring even though
 * the open itself is refused.  That is the only channel that survives the boot.
 */
#define MARBLE_MARK_BASE 0x4d000000u
#define MARBLE_MARK_IMAGE_LOADED (MARBLE_MARK_BASE | 0x01)
#define MARBLE_MARK_CLASS_READY (MARBLE_MARK_BASE | 0x02)
#define MARBLE_MARK_NO_MTLDEVICE (MARBLE_MARK_BASE | 0x03)
#define MARBLE_MARK_ALLOC_FAILED (MARBLE_MARK_BASE | 0x04)
#define MARBLE_MARK_NO_SPI_PROTOCOL (MARBLE_MARK_BASE | 0x06)
#define MARBLE_MARK_INIT_ENTERED (MARBLE_MARK_BASE | 0x11)
#define MARBLE_MARK_INIT_OPEN_OK (MARBLE_MARK_BASE | 0x12)
#define MARBLE_MARK_INIT_OPEN_FAIL (MARBLE_MARK_BASE | 0x13)
#define MARBLE_MARK_QUEUE_READY (MARBLE_MARK_BASE | 0x22)
#define MARBLE_MARK_QUEUE_MADE (MARBLE_MARK_BASE | 0x23)
#define MARBLE_MARK_BUFFER_MADE (MARBLE_MARK_BASE | 0x31)
#define MARBLE_MARK_COMMIT (MARBLE_MARK_BASE | 0x32)
#define MARBLE_MARK_PRESENT (MARBLE_MARK_BASE | 0x33)
#define MARBLE_MARK_ENCODER (MARBLE_MARK_BASE | 0x34)
#define MARBLE_MARK_UNKNOWN_SEL (MARBLE_MARK_BASE | 0x8000)
#define MARBLE_MARK_BRIDGE_LINKED (MARBLE_MARK_BASE | 0x41)
#define MARBLE_MARK_BRIDGE_OPENED (MARBLE_MARK_BASE | 0x42)
/* 0x4e/0x4f prefix + three ASCII characters: the ring takes one 32-bit number,
 * not a string, and a base that overlaps the tag corrupts its first byte (the
 * first attempt turned "Vul" into "Wul" by OR-ing 0x03 into it). */
#define MARBLE_MARK_BRIDGE_FAILED 0x4e000000u
#define MARBLE_MARK_BRIDGE_FAILED2 0x4f000000u

static os_log_t
marble_log(void)
{
	static os_log_t log;

	if (!log) {
		log = os_log_create("com.marble.metal", "plugin");
	}
	return log;
}

static io_service_t gService = IO_OBJECT_NULL;
static io_connect_t gConnection = IO_OBJECT_NULL;
static id gDevice;
static id gQueue;

static io_service_t
marble_service(void)
{
	if (gService == IO_OBJECT_NULL) {
		gService = IOServiceGetMatchingService(kIOMainPortDefault,
		    IOServiceMatching("IOAcceleratorES"));
	}
	return gService;
}

static void
marble_mark(uint32_t marker)
{
	io_service_t service = marble_service();
	io_connect_t connection = IO_OBJECT_NULL;

	if (service == IO_OBJECT_NULL) {
		return;
	}
	if (IOServiceOpen(service, mach_task_self(), marker, &connection) ==
	    KERN_SUCCESS && connection != IO_OBJECT_NULL) {
		IOServiceClose(connection);
	}
}

/* Per-call-site counters: a command buffer's hot path would otherwise flood the
 * ring with beacons.  Six of each is plenty to identify the layer. */
static void
marble_mark_n(uint32_t marker, int *counter, int limit)
{
	if (*counter >= limit) {
		return;
	}
	(*counter)++;
	marble_mark(marker);
}

static uint32_t
marble_sel_tag(SEL sel)
{
	const char *name = sel_getName(sel);
	uint32_t hash = 2166136261u;

	while (name && *name) {
		hash ^= (uint8_t)*name++;
		hash *= 16777619u;
	}
	return hash & 0xffff;
}

/* ---- behaviour shared by every object this plugin builds ---------------- */

/*
 * boot234: MTLAddDevice asserts conformance to MTLDevice and then to
 * MTLDeviceSPI.  Rather than discovering each private variant with a boot,
 * answer for the whole family by name; everything else is the superclass's.
 */
static BOOL
marble_conforms_to_protocol(id self, SEL _cmd, Protocol *protocol)
{
	const char *name = protocol ? protocol_getName(protocol) : NULL;
	IMP super_imp;

	(void)_cmd;
	if (name && (strncmp(name, "MTLDevice", 9) == 0 ||
	    strncmp(name, "MTLCommandQueue", 15) == 0 ||
	    strncmp(name, "MTLCommandBuffer", 16) == 0)) {
		return YES;
	}
	super_imp = class_getMethodImplementation(
	    class_getSuperclass(object_getClass(self)),
	    @selector(conformsToProtocol:));
	return super_imp ? ((BOOL (*)(id, SEL, Protocol *))super_imp)(self,
	    @selector(conformsToProtocol:), protocol) : NO;
}

static NSMethodSignature *
marble_method_signature(id self, SEL _cmd, SEL selector)
{
	static IMP super_imp;
	NSMethodSignature *signature;

	(void)_cmd;
	if (!super_imp) {
		super_imp = class_getMethodImplementation(
		    class_getSuperclass(object_getClass(self)),
		    @selector(methodSignatureForSelector:));
	}
	signature = super_imp ? ((NSMethodSignature *(*)(id, SEL, SEL))super_imp)(
	    self, @selector(methodSignatureForSelector:), selector) : nil;
	if (signature) {
		return signature;
	}
	/* The whole 16-bit tag: the low byte alone collides between selectors. */
	os_log(marble_log(), "stage3: unimplemented selector %s tag %#x",
	    sel_getName(selector), (unsigned)marble_sel_tag(selector));
	marble_mark(MARBLE_MARK_UNKNOWN_SEL | marble_sel_tag(selector));
	return [NSMethodSignature signatureWithObjCTypes:"@@:"];
}

static void
marble_forward_invocation(id self, SEL _cmd, NSInvocation *invocation)
{
	NSUInteger length;

	(void)self;
	(void)_cmd;
	length = [[invocation methodSignature] methodReturnLength];
	if (length) {
		void *zero = calloc(1, length);

		if (zero) {
			[invocation setReturnValue:zero];
			free(zero);
		}
	}
}

static void
marble_install_object_common(Class cls, const char *protocol_name)
{
	Protocol *protocol = protocol_name ? objc_getProtocol(protocol_name) : NULL;

	class_addMethod(cls, @selector(conformsToProtocol:),
	    (IMP)marble_conforms_to_protocol, "c@:@");
	class_addMethod(cls, @selector(methodSignatureForSelector:),
	    (IMP)marble_method_signature, "@@::");
	class_addMethod(cls, @selector(forwardInvocation:),
	    (IMP)marble_forward_invocation, "v@:@");
	if (protocol) {
		class_addProtocol(cls, protocol);
	}
}

static NSString *
marble_label(id self, SEL _cmd)
{
	(void)_cmd;
	return objc_getAssociatedObject(self, "marble.label");
}

static void
marble_set_label(id self, SEL _cmd, id label)
{
	(void)_cmd;
	objc_setAssociatedObject(self, "marble.label", label,
	    OBJC_ASSOCIATION_COPY_NONATOMIC);
}

static void
marble_set_submission_queue(id self, SEL _cmd, id queue)
{
	(void)_cmd;
	objc_setAssociatedObject(self, "marble.submission",
	    queue, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}

static id
marble_submission_queue(id self, SEL _cmd)
{
	(void)_cmd;
	return objc_getAssociatedObject(self, "marble.submission");
}

static void
marble_set_completion_queue(id self, SEL _cmd, id queue)
{
	(void)_cmd;
	objc_setAssociatedObject(self, "marble.completion",
	    queue, OBJC_ASSOCIATION_RETAIN_NONATOMIC);
}

static id
marble_completion_queue(id self, SEL _cmd)
{
	(void)_cmd;
	return objc_getAssociatedObject(self, "marble.completion");
}

static void
marble_noop(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
}

static BOOL
marble_yes(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return YES;
}

static uint64_t
marble_zero(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return 0;
}

static NSUInteger
marble_max_command_buffers(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return 64;
}

static NSUInteger
marble_one(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return 1;
}

/* ---- the device -------------------------------------------------------- */

static id
marble_init_with_accelerator_port(id self, SEL _cmd, io_service_t port)
{
	kern_return_t kr;

	(void)_cmd;
	gService = port;
	marble_mark(MARBLE_MARK_INIT_ENTERED);
	/*
	 * Middle route: the reference frontend builds a full Metal object graph
	 * ("NativeBridgeMetalDevice", an _MTLDevice subclass with every method)
	 * once it has a device.  Handing its object back from -init is how this
	 * plugin gets that graph without re-implementing it; Metal accepts a
	 * substitute object from -init.
	 */
	{
		typedef id (*RefOpen)(const char *, const char *, unsigned long long,
		    void (*)(const char *, const char *));
		extern id native_bridge_metal_open(const char *loader,
		    const char *cache, unsigned long long registryID,
		    void (*missing)(const char *, const char *)) __attribute__((weak));
		char library[1024];
		Dl_info info = {};
		unsigned long long registryID = 0;

		if (native_bridge_metal_open && dladdr((const void *)&marble_init_with_accelerator_port, &info) &&
		    info.dli_fname && strrchr(info.dli_fname, '/')) {
			const char *slash = strrchr(info.dli_fname, '/');
			snprintf(library, sizeof library, "%.*s/libvulkan_freedreno.dylib",
			    (int)(slash - info.dli_fname), info.dli_fname);
			(void)IORegistryEntryGetRegistryEntryID(port, &registryID);
			mkdir("/private/var/tmp/marble-metal-cache", 0700);
			/* The absolute path the working plugin opens through: the
			 * frontend's dladdr-derived one may differ (different bundle
			 * view) and it reports no reason when the open fails. */
			/* Experiment: force Turnip's sysmem rendering to tell whether the
			 * unmapped GPU address comes from the GMEM/binning path. */
			if(getenv("MARBLE_TU_SYSMEM")) setenv("TU_DEBUG","sysmem",1);
						id device = ((RefOpen)native_bridge_metal_open)(
			    "/System/Library/Extensions/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib",
			    "/private/var/tmp/marble-metal-cache", registryID, NULL);
			fprintf(stderr, "marblemetal: ref path=%s\n", library);
			fprintf(stderr, "marblemetal: ref open -> %s err=%s\n",
			    device ? "device" : "nil",
			    device ? "-" : (nmb_last_error() ? nmb_last_error() : "-"));
			if (device) {
				return device;
			}
		}
	}
	kr = IOServiceOpen(port, mach_task_self(), 0x08000001, &gConnection);
	os_log(marble_log(), "stage3: initWithAcceleratorPort: open %#x conn %#x",
	    kr, (unsigned)gConnection);
	marble_mark(kr == KERN_SUCCESS ? MARBLE_MARK_INIT_OPEN_OK :
	    MARBLE_MARK_INIT_OPEN_FAIL);
	if (kr != KERN_SUCCESS) {
		return nil;
	}
	/*
	 * The backend, once per process.  A failure here is not fatal to the
	 * device: Metal still gets an object, and the marker says why the GPU
	 * path is not there yet.  On a system with no Vulkan loader this is
	 * where it stops, and the tag is the reason's hash.
	 */
	{
		char error[256];

		if (marble_bridge_linked()) {
			marble_mark(MARBLE_MARK_BRIDGE_LINKED);
		}
		if (marble_bridge_open(error, sizeof(error))) {
			marble_mark(MARBLE_MARK_BRIDGE_OPENED);
			os_log(marble_log(), "stage4: bridge opened");
		} else {
			marble_mark(MARBLE_MARK_BRIDGE_FAILED |
			    marble_bridge_error_tag(error));
			marble_mark(MARBLE_MARK_BRIDGE_FAILED2 |
			    marble_bridge_error_tag(error[3] ? error + 3 : ""));
			os_log(marble_log(), "stage4: bridge refused: %{public}s", error);
		}
	}
	gDevice = self;
	return self;
}

static NSString *
marble_device_name(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return @"Marble Adreno 725";
}

static uint64_t
marble_registry_id(id self, SEL _cmd)
{
	uint64_t entry_id = 0;
	io_service_t service = marble_service();

	(void)self;
	(void)_cmd;
	if (service != IO_OBJECT_NULL) {
		IORegistryEntryGetRegistryEntryID(service, &entry_id);
	}
	return entry_id;
}

static NSUInteger
marble_max_buffer(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return 256u * 1024u * 1024u;
}

static BOOL
marble_supports_family(id self, SEL _cmd, MTLGPUFamily family)
{
	(void)self;
	(void)_cmd;
	return family == MTLGPUFamilyApple7;
}

/*
 * The port Metal handed us.  _MTLDevice answers 0, and the reference's shim
 * header is explicit about the consequence: SkyLight composites with Metal only
 * when the first device has a port, otherwise it composites in software.
 */
static io_service_t
marble_accelerator_port(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return gService;
}

/* ---- the command queue and its command buffers ------------------------- */

static Class gQueueClass;
static Class gBufferClass;

static Class marble_queue_class(void);
static Class marble_buffer_class(void);

static id
marble_new_command_buffer(id self, SEL _cmd)
{
	static int made;
	Class cls = marble_buffer_class();
	NmbQueue *queue = marble_ivar(self, "_queue");
	id command;

	(void)_cmd;
	if (!cls) {
		return nil;
	}
	command = [cls alloc];
	if (command && queue) {
		marble_set_ivar(command, "_command", nmb_command_buffer_new(queue));
	}
	marble_mark_n(MARBLE_MARK_BUFFER_MADE, &made, 6);
	return command;
}

static id
marble_new_command_queue(id self, SEL _cmd)
{
	static int made;
	Class cls = marble_queue_class();
	id queue;

	(void)self;
	(void)_cmd;
	if (!cls) {
		return nil;
	}
	queue = [cls alloc];
	if (queue) {
		marble_set_ivar(queue, "_queue", nmb_queue_new(marble_bridge_device()));
		gQueue = queue;
	}
	marble_mark_n(MARBLE_MARK_QUEUE_MADE, &made, 4);
	return queue;
}

static id
marble_queue_device(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return gDevice;
}

static id
marble_buffer_queue(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return gQueue;
}

static void
marble_buffer_commit(id self, SEL _cmd)
{
	static int committed;
	NSArray *handlers;

	(void)_cmd;
	{
		NmbCommandBuffer *command = marble_ivar(self, "_command");

		if (command) {
			(void)nmb_command_buffer_commit(command);
		}
	}
	marble_mark_n(MARBLE_MARK_COMMIT, &committed, 6);
	handlers = objc_getAssociatedObject(self, "marble.completed");
	for (void (^handler)(id) in handlers) {
		dispatch_async(dispatch_get_global_queue(
		    QOS_CLASS_USER_INITIATED, 0), ^{
			handler(self);
		});
	}
	os_log(marble_log(), "stage3: commit, %lu completion handlers",
	    (unsigned long)[handlers count]);
}

static void
marble_buffer_add_completed(id self, SEL _cmd, void (^handler)(id))
{
	NSMutableArray *handlers;

	(void)_cmd;
	if (!handler) {
		return;
	}
	handlers = objc_getAssociatedObject(self, "marble.completed");
	if (!handlers) {
		handlers = [NSMutableArray array];
		objc_setAssociatedObject(self, "marble.completed", handlers,
		    OBJC_ASSOCIATION_RETAIN_NONATOMIC);
	}
	[handlers addObject:[handler copy]];
}

static void
marble_buffer_present(id self, SEL _cmd, id drawable)
{
	static int presented;

	(void)self;
	(void)_cmd;
	(void)drawable;
	marble_mark_n(MARBLE_MARK_PRESENT, &presented, 6);
}

static void
marble_command_wait(id self, SEL _cmd)
{
	NmbCommandBuffer *command = marble_ivar(self, "_command");

	(void)_cmd;
	if (command) {
		(void)nmb_command_buffer_wait(command, 5000);
	}
}

static NSUInteger
marble_buffer_status(id self, SEL _cmd)
{
	NmbCommandBuffer *command = marble_ivar(self, "_command");

	(void)_cmd;
	return command ? (NSUInteger)nmb_command_buffer_status(command) :
	    MTLCommandBufferStatusCompleted;
}

/* ---- buffers ------------------------------------------------------------ */

/*
 * The first Metal object with memory behind it.  The bridge allocates the BO
 * through the NativeAdreno ABI, so the GPU address a command buffer needs and
 * the CPU pointer the caller writes exist from the start; everything else in
 * this bundle is still a stub.
 */
static NmbBuffer *
marble_buffer_of(id self)
{
	Ivar ivar;

	if (!self) {
		return NULL;
	}
	ivar = class_getInstanceVariable(object_getClass(self), "_buffer");
	return ivar ? *(NmbBuffer **)((char *)(__bridge void *)self +
	    ivar_getOffset(ivar)) : NULL;
}

static NSUInteger
marble_buffer_length(id self, SEL _cmd)
{
	NmbBuffer *buffer = marble_buffer_of(self);

	(void)_cmd;
	return buffer ? (NSUInteger)nmb_buffer_length(buffer) : 0;
}

static void *
marble_buffer_contents(id self, SEL _cmd)
{
	NmbBuffer *buffer = marble_buffer_of(self);

	(void)_cmd;
	return buffer ? nmb_buffer_contents(buffer) : NULL;
}

static void
marble_buffer_did_modify(id self, SEL _cmd, NSRange range)
{
	(void)self;
	(void)_cmd;
	/* The connection's BOs are CPU/GPU coherent (the kernel proves it at
	 * boot), so a write needs no flush for the GPU to see it. */
	(void)range;
}

static id
marble_buffer_device(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return (id)gDevice;
}

static void
marble_buffer_dealloc(id self, SEL _cmd)
{
	NmbBuffer *buffer = marble_buffer_of(self);

	(void)_cmd;
	if (buffer) {
		nmb_buffer_release(buffer);
	}
}

static id
marble_resource_buffer_class(void)
{
	static Class cls;

	if (cls) {
		return cls;
	}
	cls = objc_allocateClassPair([NSObject class], "MarbleBuffer", 0);
	if (!cls) {
		return Nil;
	}
	if (!class_addIvar(cls, "_buffer", sizeof(void *), 3, "^v")) {
		return Nil;
	}
	class_addMethod(cls, @selector(length), (IMP)marble_buffer_length, "Q@:");
	class_addMethod(cls, @selector(contents), (IMP)marble_buffer_contents, "^v@:");
	class_addMethod(cls, @selector(didModifyRange:),
	    (IMP)marble_buffer_did_modify, "v@:{_NSRange=QQ}");
	class_addMethod(cls, @selector(device), (IMP)marble_buffer_device, "@@:");
	class_addMethod(cls, sel_registerName("dealloc"),
	    (IMP)marble_buffer_dealloc, "v@:");
	marble_install_object_common(cls, "MTLBuffer");
	objc_registerClassPair(cls);
	return cls;
}

static id
marble_buffer_wrap(NmbBuffer *backend)
{
	Class cls = marble_resource_buffer_class();
	id buffer;
	Ivar ivar;

	if (!cls || !backend) {
		return nil;
	}
	buffer = [cls alloc];
	if (!buffer) {
		nmb_buffer_release(backend);
		return nil;
	}
	ivar = class_getInstanceVariable(cls, "_buffer");
	*(NmbBuffer **)((char *)(__bridge void *)buffer + ivar_getOffset(ivar)) = backend;
	return buffer;
}

static id
marble_new_buffer_with_length(id self, SEL _cmd, NSUInteger length,
    NSUInteger options)
{
	id buffer;
	static int made;

	(void)self;
	(void)_cmd;
	buffer = marble_buffer_wrap(marble_bridge_device() ?
	    nmb_buffer_new(marble_bridge_device(), (uint64_t)length,
	    (uint64_t)options, NULL) : NULL);
	marble_mark_n(MARBLE_MARK_BUFFER_MADE, &made, 6);
	return buffer;
}

static id
marble_new_buffer_with_bytes(id self, SEL _cmd, const void *bytes,
    NSUInteger length, NSUInteger options)
{
	(void)self;
	(void)_cmd;
	return marble_buffer_wrap(marble_bridge_device() ?
	    nmb_buffer_new(marble_bridge_device(), (uint64_t)length,
	    (uint64_t)options, bytes) : NULL);
}

static void
marble_one_arg(id self, SEL _cmd, id value)
{
	(void)self; (void)_cmd; (void)value;
}

static void
marble_one_scalar(id self, SEL _cmd, unsigned long value)
{
	(void)self; (void)_cmd; (void)value;
}

static void
marble_encoder_fill(id self, SEL _cmd, id buffer, NSRange range, unsigned char value)
{
	static int filled;
	NmbEncoder *encoder = marble_ivar(self, "_encoder");
	NmbBuffer *target = marble_ivar(buffer, "_buffer");

	(void)_cmd;
	if (encoder && target) {
		(void)nmb_blit_fill_buffer(encoder, target,
		    (uint64_t)range.location,
		    (uint64_t)(range.location + range.length), value);
	}
	marble_mark_n(MARBLE_MARK_PRESENT, &filled, 6);
}

static void
marble_encoder_copy(id self, SEL _cmd, id from, unsigned long from_offset,
    id to, unsigned long to_offset, unsigned long size)
{
	(void)self; (void)_cmd; (void)from; (void)from_offset; (void)to;
	(void)to_offset; (void)size;
}

static void
marble_encoder_set_buffer(id self, SEL _cmd, id buffer, unsigned long offset,
    unsigned long index)
{
	(void)self; (void)_cmd; (void)buffer; (void)offset; (void)index;
}

static void
marble_encoder_set_bytes(id self, SEL _cmd, const void *bytes,
    unsigned long length, unsigned long index)
{
	(void)self; (void)_cmd; (void)bytes; (void)length; (void)index;
}

static void
marble_encoder_dispatch(id self, SEL _cmd, struct { unsigned long a, b, c; } threads,
    struct { unsigned long a, b, c; } per_threadgroup)
{
	(void)self; (void)_cmd; (void)threads; (void)per_threadgroup;
}

static void
marble_encoder_draw(id self, SEL _cmd, unsigned long type,
    unsigned long start, unsigned long count)
{
	(void)self; (void)_cmd; (void)type; (void)start; (void)count;
}

static void
marble_encoder_viewport(id self, SEL _cmd,
    struct { double a, b, c, d, e, f; } viewport)
{
	(void)self; (void)_cmd; (void)viewport;
}

static void
marble_encoder_scissor(id self, SEL _cmd,
    struct { unsigned long a, b, c, d; } rect)
{
	(void)self; (void)_cmd; (void)rect;
}

/* ---- command encoders ---------------------------------------------------- */

/*
 * The three encoders record nothing yet; they exist so the caller's sequence
 * (encoder, fill/draw/set, endEncoding, commit) runs to the end.  A nil encoder
 * took the probe down inside -blitCommandEncoder, which is why these answer with
 * an object now.
 */
static Class gEncoderClass;

static void
marble_encoder_end(id self, SEL _cmd)
{
	NmbEncoder *encoder = marble_ivar(self, "_encoder");

	(void)_cmd;
	if (encoder) {
		(void)nmb_encoder_end(encoder);
		marble_set_ivar(self, "_encoder", NULL);
	}
}


static id
marble_new_encoder(id self, SEL _cmd)
{
	static int made;
	Class cls = gEncoderClass;

	(void)self;
	(void)_cmd;
	if (!cls) {
		cls = objc_allocateClassPair([NSObject class], "MarbleCommandEncoder", 0);
		if (!cls) {
			return nil;
		}
		if (!class_addIvar(cls, "_encoder", sizeof(void *), 3, "^v")) {
			return nil;
		}
		class_addMethod(cls, @selector(device), (IMP)marble_queue_device, "@@:");
		class_addMethod(cls, @selector(label), (IMP)marble_label, "@@:");
		class_addMethod(cls, @selector(setLabel:), (IMP)marble_set_label, "v@:@");
		class_addMethod(cls, @selector(endEncoding), (IMP)marble_encoder_end, "v@:");
		class_addMethod(cls, @selector(insertDebugSignpost:),
		    (IMP)marble_set_label, "v@:@");
		class_addMethod(cls, @selector(pushDebugGroup:),
		    (IMP)marble_set_label, "v@:@");
		class_addMethod(cls, @selector(popDebugGroup), (IMP)marble_noop, "v@:");
		class_addMethod(cls, @selector(fillBuffer:range:value:),
		    (IMP)marble_encoder_fill, "v@:@{_NSRange=QQ}C");
		class_addMethod(cls, @selector(copyFromBuffer:sourceOffset:toBuffer:destinationOffset:size:),
		    (IMP)marble_encoder_copy, "v@:@@Q@@Q");
		class_addMethod(cls, @selector(setBuffer:offset:atIndex:),
		    (IMP)marble_encoder_set_buffer, "v@:@@QQ");
		class_addMethod(cls, @selector(setBytes:length:atIndex:),
		    (IMP)marble_encoder_set_bytes, "v@:^vQQ");
		class_addMethod(cls, @selector(setComputePipelineState:),
		    (IMP)marble_one_arg, "v@:@");
		class_addMethod(cls, @selector(dispatchThreadgroups:threadsPerThreadgroup:),
		    (IMP)marble_encoder_dispatch, "v@:{_MTLSize=QQQ}{_MTLSize=QQQ}");
		class_addMethod(cls, @selector(dispatchThreads:threadsPerThreadgroup:),
		    (IMP)marble_encoder_dispatch, "v@:{_MTLSize=QQQ}{_MTLSize=QQQ}");
		class_addMethod(cls, @selector(setRenderPipelineState:),
		    (IMP)marble_one_arg, "v@:@");
		class_addMethod(cls, @selector(setVertexBuffer:offset:atIndex:),
		    (IMP)marble_encoder_set_buffer, "v@:@@QQ");
		class_addMethod(cls, @selector(setFragmentBuffer:offset:atIndex:),
		    (IMP)marble_encoder_set_buffer, "v@:@@QQ");
		class_addMethod(cls, @selector(setVertexBytes:length:atIndex:),
		    (IMP)marble_encoder_set_bytes, "v@:^vQQ");
		class_addMethod(cls, @selector(setFragmentBytes:length:atIndex:),
		    (IMP)marble_encoder_set_bytes, "v@:^vQQ");
		class_addMethod(cls, @selector(drawPrimitives:vertexStart:vertexCount:),
		    (IMP)marble_encoder_draw, "v@:QQQ");
		class_addMethod(cls, @selector(setCullMode:), (IMP)marble_one_scalar, "v@:Q");
		class_addMethod(cls, @selector(setFrontFacingWinding:),
		    (IMP)marble_one_scalar, "v@:Q");
		class_addMethod(cls, @selector(setViewport:),
		    (IMP)marble_encoder_viewport, "v@:{_MTLViewport=dddddd}");
		class_addMethod(cls, @selector(setScissorRect:),
		    (IMP)marble_encoder_scissor, "v@:{_MTLScissorRect=QQQQ}");
		marble_install_object_common(cls, NULL);
		objc_registerClassPair(cls);
		gEncoderClass = cls;
	}
	marble_mark_n(MARBLE_MARK_ENCODER, &made, 6);
	{
		id encoder = [gEncoderClass alloc];
		NmbCommandBuffer *command = marble_ivar(self, "_command");

		if (encoder && command) {
			marble_set_ivar(encoder, "_encoder", nmb_blit_encoder_new(command));
		}
		return encoder;
	}
}

/* ---- backend accessors --------------------------------------------------- */

/* Each Metal object that has a backend keeps the bridge handle in one ivar, so
 * a call that arrives before its object exists answers NULL instead of
 * dereferencing whatever the runtime handed over. */
static void *
marble_ivar(id self, const char *name)
{
	Ivar ivar;

	if (!self) {
		return NULL;
	}
	ivar = class_getInstanceVariable(object_getClass(self), name);
	return ivar ? *(void **)((char *)(__bridge void *)self +
	    ivar_getOffset(ivar)) : NULL;
}

static void
marble_set_ivar(id self, const char *name, void *value)
{
	Ivar ivar;

	if (!self) {
		return;
	}
	ivar = class_getInstanceVariable(object_getClass(self), name);
	if (ivar) {
		*(void **)((char *)(__bridge void *)self + ivar_getOffset(ivar)) = value;
	}
}

/* ---- building the classes ---------------------------------------------- */

static Class
marble_queue_class(void)
{
	Class cls;

	if (gQueueClass) {
		return gQueueClass;
	}
	/*
	 * NSObject, not _MTLCommandQueue.  Subclassing the private class inherits
	 * its sixty methods, every one of which reads state Apple's real -init
	 * would have built; boot236 crashed in exactly one of them.
	 */
	cls = objc_allocateClassPair([NSObject class], "MarbleCommandQueue", 0);
	if (!cls) {
		marble_mark(MARBLE_MARK_ALLOC_FAILED);
		return Nil;
	}
	if (!class_addIvar(cls, "_queue", sizeof(void *), 3, "^v")) {
		return Nil;
	}
	class_addMethod(cls, @selector(device), (IMP)marble_queue_device, "@@:");
	class_addMethod(cls, @selector(label), (IMP)marble_label, "@@:");
	class_addMethod(cls, @selector(setLabel:), (IMP)marble_set_label, "v@:@");
	/* -commandBuffer is the iOS spelling, -newCommandBuffer the older one. */
	class_addMethod(cls, @selector(commandBuffer),
	    (IMP)marble_new_command_buffer, "@@:");
	class_addMethod(cls, @selector(commandBufferWithDescriptor:),
	    (IMP)marble_new_command_buffer, "@@:@");
	class_addMethod(cls, @selector(commandBufferWithUnretainedReferences),
	    (IMP)marble_new_command_buffer, "@@:");
	class_addMethod(cls, @selector(newCommandBuffer),
	    (IMP)marble_new_command_buffer, "@@:");
	class_addMethod(cls, @selector(insertDebugCaptureBoundary),
	    (IMP)marble_noop, "v@:");
	class_addMethod(cls, @selector(finish), (IMP)marble_noop, "v@:");
	/* A dispatch queue must not go through OBJC_ASSOCIATION_COPY: boot237 died
	 * on -[OS_dispatch_queue_serial copyWithZone:].  RETAIN is fine - dispatch
	 * objects are Objective-C objects - and keeping it means the getter can
	 * answer with what CoreAnimation set, instead of the 0 that boot239's
	 * crash inside Metal pointed at. */
	class_addMethod(cls, @selector(setSubmissionQueue:),
	    (IMP)marble_set_submission_queue, "v@:@");
	class_addMethod(cls, @selector(submissionQueue),
	    (IMP)marble_submission_queue, "@@:");
	class_addMethod(cls, @selector(setCompletionQueue:),
	    (IMP)marble_set_completion_queue, "v@:@");
	class_addMethod(cls, @selector(completionQueue),
	    (IMP)marble_completion_queue, "@@:");
	class_addMethod(cls, @selector(maxCommandBufferCount),
	    (IMP)marble_max_command_buffers, "Q@:");
	class_addMethod(cls, @selector(numCommandBuffers), (IMP)marble_zero, "Q@:");
	class_addMethod(cls, @selector(getGPUPriority), (IMP)marble_one, "Q@:");
	class_addMethod(cls, @selector(getBackgroundGPUPriority), (IMP)marble_one,
	    "Q@:");
	class_addMethod(cls, @selector(setGPUPriority:), (IMP)marble_yes, "B@:Q");
	class_addMethod(cls, @selector(setBackgroundGPUPriority:),
	    (IMP)marble_yes, "B@:Q");
	class_addMethod(cls, @selector(isProfilingEnabled), (IMP)marble_zero,
	    "B@:");
	class_addMethod(cls, @selector(setProfilingEnabled:), (IMP)marble_noop,
	    "v@:B");
	class_addMethod(cls, @selector(skipRender), (IMP)marble_zero, "B@:");
	class_addMethod(cls, @selector(setSkipRender:), (IMP)marble_noop, "v@:B");
	class_addMethod(cls, @selector(executionEnabled), (IMP)marble_yes, "B@:");
	class_addMethod(cls, @selector(setExecutionEnabled:), (IMP)marble_noop,
	    "v@:B");
	class_addMethod(cls, @selector(addPerfSampleHandler:), (IMP)marble_noop,
	    "v@:@?");
	marble_install_object_common(cls, "MTLCommandQueue");
	objc_registerClassPair(cls);
	marble_mark(MARBLE_MARK_QUEUE_READY);
	gQueueClass = cls;
	return cls;
}

static Class
marble_buffer_class(void)
{
	Class cls;

	if (gBufferClass) {
		return gBufferClass;
	}
	cls = objc_allocateClassPair([NSObject class], "MarbleCommandBuffer", 0);
	if (!cls) {
		marble_mark(MARBLE_MARK_ALLOC_FAILED);
		return Nil;
	}
	if (!class_addIvar(cls, "_command", sizeof(void *), 3, "^v")) {
		return Nil;
	}
	class_addMethod(cls, @selector(commandQueue), (IMP)marble_buffer_queue, "@@:");
	class_addMethod(cls, @selector(device), (IMP)marble_queue_device, "@@:");
	class_addMethod(cls, @selector(label), (IMP)marble_label, "@@:");
	class_addMethod(cls, @selector(setLabel:), (IMP)marble_set_label, "v@:@");
	class_addMethod(cls, @selector(commit), (IMP)marble_buffer_commit, "v@:");
	class_addMethod(cls, @selector(enqueue), (IMP)marble_noop, "v@:");
	class_addMethod(cls, @selector(waitUntilCompleted),
	    (IMP)marble_command_wait, "v@:");
	class_addMethod(cls, @selector(waitUntilScheduled), (IMP)marble_noop,
	    "v@:");
	class_addMethod(cls, @selector(status), (IMP)marble_buffer_status, "Q@:");
	class_addMethod(cls, @selector(error), (IMP)marble_zero, "@@:");
	class_addMethod(cls, @selector(retainedReferences), (IMP)marble_yes,
	    "B@:");
	class_addMethod(cls, @selector(addCompletedHandler:),
	    (IMP)marble_buffer_add_completed, "v@:@?");
	class_addMethod(cls, @selector(addScheduledHandler:),
	    (IMP)marble_buffer_add_completed, "v@:@?");
	class_addMethod(cls, @selector(presentDrawable:),
	    (IMP)marble_buffer_present, "v@:@");
	class_addMethod(cls, @selector(presentDrawable:atTime:),
	    (IMP)marble_buffer_present, "v@:@d");
	class_addMethod(cls, @selector(pushDebugGroup:), (IMP)marble_set_label,
	    "v@:@");
	class_addMethod(cls, @selector(popDebugGroup), (IMP)marble_noop, "v@:");
	class_addMethod(cls, @selector(renderCommandEncoderWithDescriptor:),
	    (IMP)marble_new_encoder, "@@:@");
	class_addMethod(cls, @selector(computeCommandEncoder),
	    (IMP)marble_new_encoder, "@@:");
	class_addMethod(cls, @selector(blitCommandEncoder),
	    (IMP)marble_new_encoder, "@@:");
	class_addMethod(cls, @selector(computeCommandEncoderWithDescriptor:),
	    (IMP)marble_new_encoder, "@@:@");
	class_addMethod(cls, @selector(blitCommandEncoderWithDescriptor:),
	    (IMP)marble_new_encoder, "@@:@");
	marble_install_object_common(cls, "MTLCommandBuffer");
	objc_registerClassPair(cls);
	gBufferClass = cls;
	return cls;
}

static Class
marble_device_class(void)
{
	Class base = NSClassFromString(@"_MTLDevice");
	Class cls;

	if (!base) {
		marble_mark(MARBLE_MARK_NO_MTLDEVICE);
		return Nil;
	}
	cls = objc_allocateClassPair(base, "NativeAdrenoMetalDevice", 0);
	if (!cls) {
		marble_mark(MARBLE_MARK_ALLOC_FAILED);
		return Nil;
	}
	class_addMethod(cls, @selector(initWithAcceleratorPort:),
	    (IMP)marble_init_with_accelerator_port, "@@:I");
	class_addMethod(cls, @selector(name), (IMP)marble_device_name, "@@:");
	class_addMethod(cls, @selector(registryID), (IMP)marble_registry_id, "Q@:");
	class_addMethod(cls, @selector(hasUnifiedMemory), (IMP)marble_yes, "B@:");
	class_addMethod(cls, @selector(recommendedMaxWorkingSetSize),
	    (IMP)marble_zero, "Q@:");
	class_addMethod(cls, @selector(maxBufferLength), (IMP)marble_max_buffer,
	    "Q@:");
	class_addMethod(cls, @selector(supportsFamily:),
	    (IMP)marble_supports_family, "B@:q");
	class_addMethod(cls, @selector(acceleratorPort),
	    (IMP)marble_accelerator_port, "I@:");
	class_addMethod(cls, @selector(newCommandQueue),
	    (IMP)marble_new_command_queue, "@@:");
	class_addMethod(cls, @selector(newBufferWithLength:options:),
	    (IMP)marble_new_buffer_with_length, "@@:QQ");
	class_addMethod(cls, @selector(newBufferWithBytes:length:options:),
	    (IMP)marble_new_buffer_with_bytes, "@@:^vQQ");
	class_addMethod(cls, @selector(newCommandQueueWithMaxCommandBufferCount:),
	    (IMP)marble_new_command_queue, "@@:Q");
	class_addMethod(cls, @selector(newCommandQueueWithDescriptor:),
	    (IMP)marble_new_command_queue, "@@:@");
	marble_install_object_common(cls, "MTLDevice");
	{
		Protocol *spi = objc_getProtocol("MTLDeviceSPI");

		if (!spi || !class_addProtocol(cls, spi)) {
			marble_mark(MARBLE_MARK_NO_SPI_PROTOCOL);
		}
	}
	objc_registerClassPair(cls);
	return cls;
}

/* ---- entry ------------------------------------------------------------- */

@interface MarbleMetalPluginLoader : NSObject
@end

@implementation MarbleMetalPluginLoader

+ (void)load
{
	marble_mark(MARBLE_MARK_IMAGE_LOADED);
	if (NSClassFromString(@"NativeAdrenoMetalDevice")) {
		marble_mark(MARBLE_MARK_CLASS_READY);
		return;
	}
	if (marble_device_class()) {
		marble_mark(MARBLE_MARK_CLASS_READY);
		os_log(marble_log(), "stage3: device class registered");
	}
}

@end
