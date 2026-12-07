/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/*
 * The Metal discovery anchor.
 *
 * userspace asks IOServiceMatching("IOAcceleratorES") and then reads
 * MetalPluginName off the matching service; the class name is the whole ABI
 * surface at this stage, so this is a plain IOService whose metaclass carries
 * that name.  The Adreno command-processor stack above it (MarbleAdreno) has
 * already brought the GMU and the GPU context up by the time this object is
 * published, and the user client that will carry the real ABI is a later step.
 */
#include <IOKit/IOService.h>
#include <IOKit/IOLib.h>
#include <libkern/c++/OSMetaClass.h>

class IOAcceleratorES : public IOService {
	OSDeclareDefaultStructors(IOAcceleratorES);

public:
	bool init();
	void free();
	IOReturn newUserClient(task_t owningTask, void *securityID, UInt32 type,
	    IOUserClient **handler);
};

OSDefineMetaClassAndStructors(IOAcceleratorES, IOService);

bool
IOAcceleratorES::init()
{
	if (!IOService::init()) {
		return false;
	}
	setProperty("IOClass", "IOAcceleratorES");
	return true;
}

void
IOAcceleratorES::free()
{
	IOService::free();
}

IOReturn
IOAcceleratorES::newUserClient(task_t owningTask, void *securityID, UInt32 type,
    IOUserClient **handler)
{
	/* The ABI-bound user client lands with the Metal plugin work; until then a
	 * connection attempt should fail cleanly rather than fault. */
	(void)owningTask;
	(void)securityID;
	(void)type;
	if (handler) {
		*handler = NULL;
	}
	IOLog("MarbleGPU: IOAcceleratorES user client requested (type %u), not implemented yet\n",
	    (unsigned)type);
	return kIOReturnUnsupported;
}

extern "C" void
native_adreno_accelerator_static_init(void)
{
	/* The class lives in the kernel image, so its metaclass exists already;
	 * nothing to construct here. */
}

extern "C" IOService *
native_adreno_accelerator_allocate(void)
{
	IOAcceleratorES *accelerator = new IOAcceleratorES;
	if (!accelerator) {
		return NULL;
	}
	if (!accelerator->init()) {
		accelerator->free();
		return NULL;
	}
	return accelerator;
}
