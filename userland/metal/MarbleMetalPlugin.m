// SPDX-License-Identifier: MIT
/*
 * Marble Metal plugin - stage 2: be an _MTLDevice.
 *
 * Metal's accelerator discovery on this OS (verified on device, boot230) is:
 *
 *     IOServiceMatching("IOAcceleratorES")
 *       -> read the service's MetalPluginName property
 *       -> load /System/Library/Extensions/<name>.bundle
 *       -> classNamed: MetalPluginClassName
 *       -> isSubclassOfClass: _MTLDevice          <-- boot231 stopped here
 *       -> [[class alloc] initWithAcceleratorPort:service]
 *
 * boot231 proved the bundle loads, dlopen succeeds, and the class name
 * resolves - the only failed check was that the class was an NSObject.  boot232
 * proved the fix is available: objc_allocateClassPair(_MTLDevice, ...) succeeds,
 * reports the same instance size (528), and passes isSubclassOfClass:.  So this
 * stage builds the device class at runtime, because _MTLDevice has no public
 * header and cannot be named as a superclass at compile time.
 *
 * Everything this file does is observable in the *kernel* ring, not just in
 * os_log: the accelerator service's newUserClient logs the full 32-bit open
 * type before it decides anything, so each stage opens the service with a
 * unique marker type (0x4d00xxxx).  A boot log that stops at marker N is
 * therefore a precise statement about how far the plugin got, which os_log
 * alone cannot give us (the ring is all we can pull back).
 *
 * Stage 2 goal is M0 only: MTLCreateSystemDefaultDevice returns non-nil.  The
 * device answers the identity part of the MTLDevice surface and refuses to
 * create anything (no queues, no resources); the next stage starts from
 * -newCommandQueue.
 */
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOKit/IOKitLib.h>
#import <objc/runtime.h>
#include <os/log.h>
#include <mach/mach.h>
#include <string.h>

/*
 * Marker types.  The kernel prints "type %#x" for every open, so these are the
 * only channel that survives into the ring we can actually read back.
 */
#define MARBLE_MARK_BASE 0x4d000000u
#define MARBLE_MARK_IMAGE_LOADED (MARBLE_MARK_BASE | 0x01)
#define MARBLE_MARK_CLASS_READY (MARBLE_MARK_BASE | 0x02)
#define MARBLE_MARK_NO_MTLDEVICE (MARBLE_MARK_BASE | 0x03)
#define MARBLE_MARK_ALLOC_FAILED (MARBLE_MARK_BASE | 0x04)
#define MARBLE_MARK_NO_PROTOCOL (MARBLE_MARK_BASE | 0x05)
#define MARBLE_MARK_NO_SPI_PROTOCOL (MARBLE_MARK_BASE | 0x06)
#define MARBLE_MARK_INIT_ENTERED (MARBLE_MARK_BASE | 0x11)
#define MARBLE_MARK_INIT_OPEN_OK (MARBLE_MARK_BASE | 0x12)
#define MARBLE_MARK_INIT_OPEN_FAIL (MARBLE_MARK_BASE | 0x13)
#define MARBLE_MARK_NEW_QUEUE (MARBLE_MARK_BASE | 0x21)
#define MARBLE_MARK_UNKNOWN_SEL (MARBLE_MARK_BASE | 0x8000)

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
/*
 * boot234 moved the assert from line 834 to 835: MTLDevice passed and Metal
 * went straight on to MTLDeviceSPI, its private counterpart.  Rather than
 * discovering the SPI variants one boot at a time, answer for the whole family:
 * any protocol whose name begins with "MTLDevice" is one this device is
 * standing in for.  Everything else is the superclass's business.
 */
static BOOL
marble_conforms_to_protocol(id self, SEL _cmd, Protocol *protocol)
{
	const char *name = protocol ? protocol_getName(protocol) : NULL;
	IMP super_imp;

	(void)_cmd;
	if (name && strncmp(name, "MTLDevice", 9) == 0) {
		return YES;
	}
	super_imp = class_getMethodImplementation(
	    class_getSuperclass(object_getClass(self)),
	    @selector(conformsToProtocol:));
	return super_imp ? ((BOOL (*)(id, SEL, Protocol *))super_imp)(self,
	    @selector(conformsToProtocol:), protocol) : NO;
}

/*
 * _MTLDevice's own -dealloc releases the dispatch objects its real -init would
 * have created.  Our instance never ran that init, so those ivars are zero and
 * the chain starts with dispatch_release(NULL) - measured on a local host
 * build, where simply letting go of an allocated instance segfaults inside
 * libdispatch.  Holding the device here means the base class never tears down:
 * one device per process, and the leak is the price of not killing whichever
 * process drops it (on this system that could be backboardd).
 */
static id gDevice;


static io_service_t
marble_service(void)
{
	if (gService == IO_OBJECT_NULL) {
		gService = IOServiceGetMatchingService(kIOMainPortDefault,
		    IOServiceMatching("IOAcceleratorES"));
	}
	return gService;
}

/*
 * Open the accelerator with a marker type and close it again.  newUserClient
 * logs the type before validating it, so the ring records the marker even
 * though the open itself is refused.  Nothing else in the kernel is touched.
 */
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

/* FNV-1a over the selector name: the ring gets a stable 16-bit tag, and the
 * name itself goes to os_log for the case where os_log survives. */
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

/* ---- the device methods ------------------------------------------------ */

static id
marble_init_with_accelerator_port(id self, SEL _cmd, io_service_t port)
{
	kern_return_t kr;

	(void)_cmd;
	gService = port;
	marble_mark(MARBLE_MARK_INIT_ENTERED);

	/*
	 * Same type Metal uses (1 | (0x800 << 16)); boot232 confirmed the kernel
	 * accepts it and returns a connection, so a failure here is real.
	 */
	kr = IOServiceOpen(port, mach_task_self(), 0x08000001, &gConnection);
	os_log(marble_log(), "stage2: initWithAcceleratorPort: open %#x conn %#x",
	    kr, (unsigned)gConnection);
	marble_mark(kr == KERN_SUCCESS ? MARBLE_MARK_INIT_OPEN_OK :
	    MARBLE_MARK_INIT_OPEN_FAIL);
	if (kr != KERN_SUCCESS) {
		return nil;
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

static BOOL
marble_has_unified_memory(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return YES;
}

static uint64_t
marble_recommended_working_set(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return 0;
}

static NSUInteger
marble_max_buffer_length(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	return 256u * 1024u * 1024u;
}

/* Adreno 725 on this SoC is an Apple7-class feature set as far as the enum
 * numbering goes; claiming exactly that keeps the answer honest without
 * pretending to support families the backend does not have yet. */
static BOOL
marble_supports_family(id self, SEL _cmd, MTLGPUFamily family)
{
	(void)self;
	(void)_cmd;
	return family == MTLGPUFamilyApple7;
}

/* M1 lives behind this call: returning nil is the honest answer until the
 * command queue exists, and the marker records that Metal asked. */
static id
marble_new_command_queue(id self, SEL _cmd)
{
	(void)self;
	(void)_cmd;
	marble_mark(MARBLE_MARK_NEW_QUEUE);
	os_log(marble_log(), "stage2: newCommandQueue -> nil (not implemented)");
	return nil;
}

/*
 * _MTLDevice has a large private surface we cannot enumerate.  Anything it
 * does not implement itself lands here instead of raising
 * doesNotRecognizeSelector:, which would kill whichever process is asking -
 * possibly backboardd.  The return value is zeroed, which is the correct
 * answer for every pointer and integer return and wrong only for structs; the
 * selector tag in the ring says which one it was.
 */
static NSMethodSignature *
marble_method_signature(id self, SEL _cmd, SEL selector)
{
	NSMethodSignature *signature;
	static IMP super_imp;

	(void)_cmd;
	/*
	 * Ask the superclass directly.  Sending -methodSignatureForSelector: to
	 * self would come straight back here: this very method is on the class
	 * being built.
	 */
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
	os_log(marble_log(), "stage2: unimplemented selector %s", sel_getName(selector));
	marble_mark(MARBLE_MARK_UNKNOWN_SEL | (marble_sel_tag(selector) & 0xff));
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

/* ---- building the class ------------------------------------------------ */

static Class
marble_build_device_class(void)
{
	Class base = NSClassFromString(@"_MTLDevice");
	Class device;

	if (!base) {
		/* Metal is a hard dependency of this bundle, so this means the
		 * bundle was loaded into a process without Metal - not our case,
		 * but worth a marker. */
		marble_mark(MARBLE_MARK_NO_MTLDEVICE);
		return Nil;
	}
	device = objc_allocateClassPair(base, "NativeAdrenoMetalDevice", 0);
	if (!device) {
		marble_mark(MARBLE_MARK_ALLOC_FAILED);
		return Nil;
	}
	class_addMethod(device, @selector(initWithAcceleratorPort:),
	    (IMP)marble_init_with_accelerator_port, "@@:I");
	class_addMethod(device, @selector(name), (IMP)marble_device_name, "@@:");
	class_addMethod(device, @selector(registryID), (IMP)marble_registry_id, "Q@:");
	class_addMethod(device, @selector(hasUnifiedMemory),
	    (IMP)marble_has_unified_memory, "c@:");
	class_addMethod(device, @selector(recommendedMaxWorkingSetSize),
	    (IMP)marble_recommended_working_set, "Q@:");
	class_addMethod(device, @selector(maxBufferLength),
	    (IMP)marble_max_buffer_length, "Q@:");
	class_addMethod(device, @selector(supportsFamily:),
	    (IMP)marble_supports_family, "c@:q");
	class_addMethod(device, @selector(newCommandQueue),
	    (IMP)marble_new_command_queue, "@@:");
	class_addMethod(device, @selector(methodSignatureForSelector:),
	    (IMP)marble_method_signature, "@@::");
	class_addMethod(device, @selector(forwardInvocation:),
	    (IMP)marble_forward_invocation, "v@:@");
	class_addMethod(device, @selector(conformsToProtocol:),
	    (IMP)marble_conforms_to_protocol, "c@:@");
	/*
	 * boot233 reached MTLAddDevice and died on
	 *     failed assertion [newDevice conformsToProtocol:@protocol(MTLDevice)]
	 * Being an _MTLDevice subclass is not enough; the object must also claim
	 * the public protocol.  class_addProtocol is the whole fix: verified on a
	 * local host build that it flips conformsToProtocol: from 0 to 1 without
	 * the required methods being implemented, because the check reads the
	 * class's protocol list, not its method list.
	 */
	if (!class_addProtocol(device, @protocol(MTLDevice))) {
		marble_mark(MARBLE_MARK_NO_PROTOCOL);
	}
	/*
	 * The private half of the same contract.  objc_getProtocol by name is the
	 * only way in: MTLDeviceSPI has no header, but it is registered at runtime
	 * whenever Metal is loaded (verified on a local host build, where
	 * class_addProtocol flips its conformance the same way).
	 */
	{
		Protocol *spi = objc_getProtocol("MTLDeviceSPI");

		if (!spi || !class_addProtocol(device, spi)) {
			marble_mark(MARBLE_MARK_NO_SPI_PROTOCOL);
		}
	}
	objc_registerClassPair(device);
	return device;
}

/*
 * +load is the moment the image becomes part of the process, and therefore the
 * earliest point at which the class Metal is about to ask for can exist.  Two
 * markers: "the image ran" and "the class is registered" - if a boot shows the
 * first without the second, the failure is in building the class; if it shows
 * neither, Metal never loaded this image and the plugin path itself is the
 * question, not the class.
 */
@interface MarbleMetalPluginLoader : NSObject
@end

@implementation MarbleMetalPluginLoader

+ (void)load
{
	Class existing = NSClassFromString(@"NativeAdrenoMetalDevice");

	marble_mark(MARBLE_MARK_IMAGE_LOADED);
	if (existing) {
		marble_mark(MARBLE_MARK_CLASS_READY);
		return;
	}
	if (marble_build_device_class()) {
		marble_mark(MARBLE_MARK_CLASS_READY);
		os_log(marble_log(), "stage2: NativeAdrenoMetalDevice registered, "
		    "instance size %zu", class_getInstanceSize(
		    NSClassFromString(@"NativeAdrenoMetalDevice")));
	}
}

@end
