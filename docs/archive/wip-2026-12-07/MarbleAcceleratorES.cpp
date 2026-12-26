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
#include <pexpert/pexpert.h>
#include <sys/proc.h>
#include <sys/proc_info.h>
#include <sys/proc_internal.h>
#include <IOKit/IOUserClient.h>

/*
 * Stage 2.  backboardd opens type 1 and then drives the accelerator through
 * scalar/struct methods; the selector numbers and argument shapes are what this
 * class discovers first, by logging every call and answering
 * kIOReturnUnsupported until each one is implemented from that evidence.
 */
/*
 * The NativeAdreno ABI lives in Adreno740/NativeAdrenoPublish.cpp: a
 * AGXDeviceUserClient with the NTNL tunnel, the 16 ABI methods, BO views and
 * clientMemoryForType.  Turnip's Darwin KNL opens the service with type 0x4147
 * (NativeAdrenoPluginOpenType) and expects exactly that connection.
 */
extern "C" IOReturn native_adreno_new_user_client(IOService *provider,
    task_t owningTask, void *securityID, UInt32 type, OSDictionary *properties,
    IOUserClient **handler, unsigned limit);

class NativeAdrenoAcceleratorClient : public IOUserClient {
	OSDeclareDefaultStructors(NativeAdrenoAcceleratorClient);

public:
	static IOUserClient *withProvider(IOService *provider, UInt32 type,
	    IOUserClient **handler);
	bool initWithProvider(IOService *provider, UInt32 type);
	IOReturn externalMethod(uint32_t selector, IOExternalMethodArguments *args,
	    IOExternalMethodDispatch *dispatch, OSObject *target, void *reference);
};

OSDefineMetaClassAndStructors(NativeAdrenoAcceleratorClient, IOUserClient);

IOUserClient *
NativeAdrenoAcceleratorClient::withProvider(IOService *provider, UInt32 type,
    IOUserClient **handler)
{
	NativeAdrenoAcceleratorClient *client = new NativeAdrenoAcceleratorClient;

	if (!client) {
		return NULL;
	}
	if (!client->initWithProvider(provider, type)) {
		client->release();
		return NULL;
	}
	if (handler) {
		*handler = client;
	}
	return client;
}

bool
NativeAdrenoAcceleratorClient::initWithProvider(IOService *provider, UInt32 type)
{
	if (!IOUserClient::initWithTask(current_task(), NULL, type)) {
		return false;
	}
	if (!provider || !attach(provider)) {
		return false;
	}
	return true;
}

IOReturn
NativeAdrenoAcceleratorClient::externalMethod(uint32_t selector,
    IOExternalMethodArguments *args, IOExternalMethodDispatch *dispatch,
    OSObject *target, void *reference)
{
	IOLog("MARBLE ABI: sel=%u scalarIn=%u scalarOut=%u structIn=%u structOut=%u\n",
	    (unsigned)selector, (unsigned)(args ? args->scalarInputCount : 0),
	    (unsigned)(args ? args->scalarOutputCount : 0),
	    (unsigned)(args ? args->structureInputSize : 0),
	    (unsigned)(args ? args->structureOutputSize : 0));
	/*
	 * Every scalar argument is ground truth for the dispatch table.  Dump all
	 * of them for the two selectors GPT flagged as missing from our evidence
	 * (6 = 16B struct input, 13 = 2 scalar input + 16B struct output), and for
	 * any selector that carries scalars at all, so "two scalars" is never
	 * ambiguous between "2 in" and "1 in + 1 out".
	 */
	{
		uint32_t i;
		for (i = 0; args && i < args->scalarInputCount; i++) {
			IOLog("MARBLE SCALAR: sel=%u in[%u]=%#llx\n", (unsigned)selector,
			    (unsigned)i, (unsigned long long)args->scalarInput[i]);
		}
		for (i = 0; args && i < args->scalarOutputCount; i++) {
			IOLog("MARBLE SCALAR: sel=%u out[%u]=%#llx\n", (unsigned)selector,
			    (unsigned)i, (unsigned long long)args->scalarOutput[i]);
		}
	}
	/*
	 * The payload is the part the log has not shown yet: without Apple's
	 * headers, the real bytes a client sends are the only ground truth for a
	 * structure's layout.  Dump the first 64 bytes of every structure input.
	 */
	if (args && args->structureInput && args->structureInputSize) {
		const uint8_t *b = (const uint8_t *)args->structureInput;
		unsigned n = args->structureInputSize < 64 ?
		    (unsigned)args->structureInputSize : 64;
		char line[3 * 32 + 1];
		unsigned i;

		for (i = 0; i < n && i < 32; i++) {
			snprintf(&line[i * 3], 4, "%02x ", b[i]);
		}
		IOLog("MARBLE IN: sel=%u +00 %s\n", (unsigned)selector, line);
		if (n > 32) {
			for (i = 32; i < n; i++) {
				snprintf(&line[(i - 32) * 3], 4, "%02x ", b[i]);
			}
			IOLog("MARBLE IN: sel=%u +20 %s\n", (unsigned)selector, line);
		}
	}

	/*
	 * backboardd opens this as AGXAccelerator and asks selector 2 for a
	 * 536-byte structure before anything else.  Apple's layout is not known
	 * here, so answer with zeros and success: that is enough to see whether
	 * the client continues to the next selector, which is the next thing this
	 * log has to tell us.
	 */
	/* Selectors 2 and 0 both ask for a structure and nothing else so far:
	 * 536 bytes then 64 - the second one is the size of this driver's own
	 * NativeAdrenoAbiDeviceInfo.  Answer both with zeros and let the log say
	 * which selector the client needs next. */
	if (args && args->structureOutput && args->structureOutputSize) {
		memset(args->structureOutput, 0, args->structureOutputSize);
		return kIOReturnSuccess;
	}
	/* Everything else is accepted for now: the point of this boot is whether
	 * a client that gets "yes" everywhere can reach a usable device, or
	 * whether some selector's semantics really have to be implemented. */
	return kIOReturnSuccess;
}

class NativeAdrenoAccelerator : public IOService {
	OSDeclareDefaultStructors(NativeAdrenoAccelerator);

public:
	bool init();
	void free();
	IOReturn newUserClient(task_t owningTask, void *securityID, UInt32 type,
	    IOUserClient **handler);
	bool matchPropertyTable(OSDictionary *table, SInt32 *score);
	OSObject *copyProperty(const OSSymbol *key) const;
	OSObject *copyProperty(const OSString *key) const;
	OSObject *copyProperty(const char *key) const;
};

OSDefineMetaClassAndStructors(NativeAdrenoAccelerator, IOService);

/*
 * The discovery asks for "IOAcceleratorES" by name, and IOService's matching
 * compares that against the metaclass name - a property cannot answer for it
 * (boot214: the property said IOAcceleratorES, the match still failed).  The
 * class cannot simply take the name either: it is already registered in this
 * kernel.  So answer the match ourselves and keep the unique class name.
 */
bool
NativeAdrenoAccelerator::matchPropertyTable(OSDictionary *table, SInt32 *score)
{
	OSObject *wanted = table ? table->getObject("IOClass") : NULL;
	OSString *name = OSDynamicCast(OSString, wanted);

	if (name && (name->isEqualTo("IOAcceleratorES") ||
	    name->isEqualTo("IOAccelerator"))) {
		if (score) {
			*score = 100000;
		}
		return true;
	}
	return IOService::matchPropertyTable(table, score);
}

bool
NativeAdrenoAccelerator::init()
{
	/* iOS 16's Metal predates IOAcceleratorES; the accelerator it knows is an
	 * IOAccelerator (IOGraphicsFamily base).  marbleaccelclass=1 publishes that
	 * name instead, so one boot can say which key the discovery matches. */
	static const char *names[] = { "IOAcceleratorES", "IOAccelerator" };
	unsigned pick = 0;

	if (!IOService::init()) {
		return false;
	}
	PE_parse_boot_argn("marbleaccelclass", &pick, sizeof(pick));
	if (pick >= sizeof(names) / sizeof(names[0])) {
		pick = 0;
	}
	setProperty("IOClass", names[pick]);
	printf("MarbleGPU: accelerator service publishes IOClass=%s\n", names[pick]);
	return true;
}

static void
marble_note_property_read(const char *key)
{
	static int seen_plugin_name;
	char name[64] = {0};

	proc_name(proc_selfpid(), name, sizeof(name));
	if (key && !strcmp(key, "MetalPluginName") && !seen_plugin_name) {
		seen_plugin_name = 1;
		IOLog("MarbleGPU: %s read MetalPluginName - Metal discovery is here\n",
		    name[0] ? name : "?");
	}
	if (key && !strcmp(key, "IOClass")) {
		IOLog("MarbleGPU: %s read IOClass\n", name[0] ? name : "?");
	}
}

OSObject *
NativeAdrenoAccelerator::copyProperty(const OSSymbol *key) const
{
	marble_note_property_read(key ? key->getCStringNoCopy() : NULL);
	return IOService::copyProperty(key);
}

OSObject *
NativeAdrenoAccelerator::copyProperty(const OSString *key) const
{
	marble_note_property_read(key ? key->getCStringNoCopy() : NULL);
	return IOService::copyProperty(key);
}

OSObject *
NativeAdrenoAccelerator::copyProperty(const char *key) const
{
	marble_note_property_read(key);
	return IOService::copyProperty(key);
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
	proc_t proc = (proc_t)get_bsdtask_info(owningTask);
	OSObject *cls = getProperty("IOClass");

	(void)securityID;
	/* Print the full 32-bit type, not the low 16: the IOGPUMetalDevice init
	 * path opens with 1 | (0x800 << 16) == 0x08000001, and whether this
	 * connection is that path or a plain type-1 open is exactly what the next
	 * boot has to tell us.  Record the PID too, so "which process" survives a
	 * proc-name collision. */
	IOLog("MarbleGPU: %s open by %s (type %#x, pid %d)\n",
	    cls ? ((OSString *)cls)->getCStringNoCopy() : "?",
	    (proc && proc->p_comm[0]) ? proc->p_comm : "?",
	    (unsigned)type,
	    proc ? proc_pid(proc) : -1);
	/* 0x4147 = NativeAdrenoPluginOpenType: Turnip's Darwin KNL opens the GPU
	 * client with it (tu_knl_darwin.cc:276).  Hand it to the real ABI. */
	if (type == 0x4147 || (type >> 16) == 0x4147) {
		return native_adreno_new_user_client(this, owningTask, securityID,
		    type, NULL, handler, 0);
	}
	if (type != 1 && type != 0x08000001) {
		if (handler) {
			*handler = NULL;
		}
		return kIOReturnUnsupported;
	}
	/* Stage 2 starts by recording the call sequence; each selector answers
	 * unsupported until its ABI is known from this log. */
	{
		IOUserClient *client =
		    NativeAdrenoAcceleratorClient::withProvider(this, type, handler);

		return client ? kIOReturnSuccess : kIOReturnNoMemory;
	}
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
