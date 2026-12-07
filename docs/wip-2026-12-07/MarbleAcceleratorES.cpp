/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/*
 * The Metal discovery anchor.
 *
 * Metal matches services by the IOClass property "IOAcceleratorES" (which is
 * also a kernel symbol name, not a kext class - declaring a class by that name
 * panics in OSMetaClass as a duplicate, boot197).  So this is our own service
 * whose IOClass property carries the name Metal looks for; MarbleAdreno then
 * sets MetalPluginName / MetalPluginClassName, attaches it to the platform node
 * and registers it.
 */
#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>

class NativeAdrenoAccelerator : public IOService {
	OSDeclareDefaultStructors(NativeAdrenoAccelerator);

public:
	bool init();
	void free();
	IOReturn newUserClient(task_t owningTask, void *securityID, UInt32 type,
	    IOUserClient **handler);
};

OSDefineMetaClassAndStructors(NativeAdrenoAccelerator, IOService);

bool
NativeAdrenoAccelerator::init()
{
	if (!IOService::init()) {
		return false;
	}
	setProperty("IOClass", "IOAcceleratorES");
	return true;
}

void
NativeAdrenoAccelerator::free()
{
	IOService::free();
}

IOReturn
NativeAdrenoAccelerator::newUserClient(task_t owningTask, void *securityID, UInt32 type,
    IOUserClient **handler)
{
	/* The ABI-bound user client lands with the Metal plugin work; fail cleanly. */
	(void)owningTask;
	(void)securityID;
	(void)type;
	if (handler) {
		*handler = NULL;
	}
	IOLog("MarbleGPU: NativeAdrenoAccelerator user client requested (type %u), not implemented yet\n",
	    (unsigned)type);
	return kIOReturnUnsupported;
}

extern "C" void
native_adreno_accelerator_static_init(void)
{
	/* The class lives in the kernel image; nothing to construct. */
}

extern "C" IOService *
native_adreno_accelerator_allocate(void)
{
	NativeAdrenoAccelerator *accelerator = new NativeAdrenoAccelerator;
	if (!accelerator) {
		return NULL;
	}
	if (!accelerator->init()) {
		accelerator->free();
		return NULL;
	}
	return accelerator;
}
