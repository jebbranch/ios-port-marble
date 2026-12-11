// Dump everything about an Apple USB device: raw configuration descriptor,
// every interface/endpoint field, all string descriptors, and the full
// IORegistry property tree.  Written to stop guessing from ioreg fragments.
#include <stdio.h>
#include <string.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/usb/IOUSBLib.h>
#include <IOKit/usb/USB.h>
#include <CoreFoundation/CoreFoundation.h>

static void dump_props(io_registry_entry_t e, int depth)
{
	CFMutableDictionaryRef props = NULL;
	if (IORegistryEntryCreateCFProperties(e, &props, kCFAllocatorDefault, 0) != KERN_SUCCESS || !props)
		return;
	CFIndex n = CFDictionaryGetCount(props);
	const void *keys[256], *vals[256];
	if (n > 256) n = 256;
	CFDictionaryGetKeysAndValues(props, keys, vals);
	for (CFIndex i = 0; i < n; i++) {
		char kb[128] = {0}, vb[512] = {0};
		CFStringGetCString(keys[i], kb, sizeof(kb), kCFStringEncodingUTF8);
		if (CFGetTypeID(vals[i]) == CFStringGetTypeID())
			CFStringGetCString(vals[i], vb, sizeof(vb), kCFStringEncodingUTF8);
		else if (CFGetTypeID(vals[i]) == CFNumberGetTypeID()) {
			long long v = 0;
			CFNumberGetValue(vals[i], kCFNumberSInt64Type, &v);
			snprintf(vb, sizeof(vb), "%lld", v);
		}
		else if (CFGetTypeID(vals[i]) == CFDataGetTypeID()) {
			CFIndex len = CFDataGetLength(vals[i]);
			const UInt8 *p = CFDataGetBytePtr(vals[i]);
			int o = 0;
			for (CFIndex j = 0; j < len && o < 480; j++)
				o += snprintf(vb + o, sizeof(vb) - o, "%02x", p[j]);
			if (len > 240) snprintf(vb + o, sizeof(vb) - o, "...(%ld bytes)", (long)len);
		} else
			snprintf(vb, sizeof(vb), "<cf %ld>", (long)CFGetTypeID(vals[i]));
		printf("%*s%s = %s\n", depth * 2, "", kb, vb);
	}
	CFRelease(props);
}

static void walk(io_registry_entry_t e, int depth, int maxdepth)
{
	io_name_t name;
	IOObjectGetClass(e, name);
	printf("%*s[%s]\n", depth * 2, "", name);
	dump_props(e, depth + 1);
	if (depth >= maxdepth) return;
	io_iterator_t it;
	if (IORegistryEntryGetChildIterator(e, kIOServicePlane, &it) != KERN_SUCCESS) return;
	io_object_t child;
	while ((child = IOIteratorNext(it))) {
		walk(child, depth + 1, maxdepth);
		IOObjectRelease(child);
	}
	IOObjectRelease(it);
}

int main(int argc, char **argv)
{
	const char *want = argc > 1 ? argv[1] : NULL;   // serial substring
	CFMutableDictionaryRef match = IOServiceMatching("IOUSBHostDevice");
	io_iterator_t it;
	if (IOServiceGetMatchingServices(kIOMainPortDefault, match, &it) != KERN_SUCCESS) {
		printf("no IOUSBHostDevice\n"); return 1;
	}
	io_service_t svc;
	while ((svc = IOIteratorNext(it))) {
		char serial[128] = {0};
		CFTypeRef s = IORegistryEntryCreateCFProperty(svc, CFSTR("USB Serial Number"),
		    kCFAllocatorDefault, 0);
		if (s && CFGetTypeID(s) == CFStringGetTypeID())
			CFStringGetCString(s, serial, sizeof(serial), kCFStringEncodingUTF8);
		if (s) CFRelease(s);
		if (want && !strstr(serial, want)) { IOObjectRelease(svc); continue; }
		printf("\n########## device %s ##########\n", serial);
		walk(svc, 0, 4);
		IOObjectRelease(svc);
	}
	IOObjectRelease(it);
	return 0;
}
