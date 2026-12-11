/*
 * Runtime half of the kext prelink (route A).
 *
 * tools/prelink_build.py lays the 13 kext images into the gap that already
 * exists between __PRELINK_TEXT (0xfffffe0004004000) and __TEXT, at
 * apple_address + delta, and emits a rebind table: for every pointer that
 * reaches into Apple's kernel it records the address of the same symbol in
 * this kernel.  Because the images keep their relative layout, kext-to-kext
 * pointers need nothing.
 *
 * This file maps that blob at the fixed base the table was built for and
 * applies the rewrites.  It deliberately stops there: the kext list is not
 * handed to OSKext yet.  Mapping 48 MB into a hole in the static region is the
 * part that can fail in ways no offline tool can predict, so it gets its own
 * boot and its own evidence line before anything depends on it.
 *
 * Enabled only by marbleprelink=1; a normal boot never runs it.
 */
#include <sys/types.h>
#include <sys/systm.h>
#include <mach/vm_param.h>
#include <mach/vm_prot.h>
#include <vm/pmap.h>
#include <libkern/libkern.h>
#include <pexpert/pexpert.h>

#include <libkern/kernel_mach_header.h>
extern int marble_kernel_firmware_get(const char *path, const uint8_t **data, size_t *size);
extern void marble_log_sync(void);
extern vm_offset_t vm_kernel_slide;
#include <vm/vm_kern.h>

/*
 * The arm pmap prototypes live in osfmk/arm/pmap/pmap.h and reach osfmk through
 * <machine/pmap.h>.  A bsd/ translation unit does not see that path, and the
 * build rejects implicit declarations, so declare the two we use.  They must
 * match pmap.c exactly.
 */
extern ppnum_t pmap_find_phys(pmap_t map, addr64_t va);
extern kern_return_t pmap_enter(pmap_t pmap, vm_map_address_t v, ppnum_t pn,
    vm_prot_t prot, vm_prot_t fault_type, unsigned int flags, boolean_t wired);

#define MARBLE_PRELINK_MAGIC "SWPKR1\0\0"

struct marble_prelink_hdr {
	char magic[8];
	uint64_t base;
	uint64_t span;
	uint64_t count;
};

struct marble_prelink_reloc {
	uint64_t offset;
	uint64_t value;
};


static vm_offset_t marble_prelink_copy;   /* our own wired copy of the blob */
static const struct marble_prelink_hdr *marble_prelink_hdr;
static const struct marble_prelink_reloc *marble_prelink_reloc_tab;
static uint64_t marble_prelink_applied;

int marble_prelink_reapply(void);
const uint8_t *marble_prelink_copy_base(void);

/*
 * Re-apply the table.  Between the shim's setup and OSKext's validate pass some
 * words we relocated come back as zero (boot174-178: the segment vmaddr fields,
 * while vmsize and the rest of the blob stay intact).  Re-running the table at
 * the check makes the kext load regardless, and tells us the write really was
 * lost rather than the check being wrong.
 */
int
marble_prelink_reapply(void)
{
	uint64_t i;

	if (marble_prelink_hdr == NULL || marble_prelink_reloc_tab == NULL) {
		return -1;
	}
	for (i = 0; i < marble_prelink_hdr->count; i++) {
		*(uint64_t *)(uintptr_t)(marble_prelink_hdr->base + marble_prelink_reloc_tab[i].offset) =
		    marble_prelink_reloc_tab[i].value + vm_kernel_slide;
	}
	return 0;
}

const uint8_t *
marble_prelink_copy_base(void)
{
	return (const uint8_t *)(uintptr_t)marble_prelink_copy;
}


int
marble_prelink_setup(void)
{
	int on = 0;
	const uint8_t *rel = NULL, *bin = NULL;
	size_t rel_size = 0, bin_size = 0;
	const struct marble_prelink_hdr *hdr;
	const struct marble_prelink_reloc *reloc;
	uint64_t i;

	PE_parse_boot_argn("marbleprelink", &on, sizeof(on));
	if (on != 1) {
		return 0;
	}

	if (marble_kernel_firmware_get("prelink.rel", &rel, &rel_size) || rel == NULL) {
		printf("MARBLE PRELINK: no prelink.rel in the RAMDisk\n");
		return -1;
	}
	if (marble_kernel_firmware_get("prelink.bin", &bin, &bin_size) || bin == NULL) {
		printf("MARBLE PRELINK: no prelink.bin in the RAMDisk\n");
		return -1;
	}
	if (rel_size < sizeof(*hdr)) {
		printf("MARBLE PRELINK: table too short (%lu)\n", (unsigned long)rel_size);
		return -1;
	}

	hdr = (const struct marble_prelink_hdr *)rel;
	if (memcmp(hdr->magic, MARBLE_PRELINK_MAGIC, sizeof(hdr->magic)) != 0) {
		printf("MARBLE PRELINK: bad magic in table\n");
		return -1;
	}
	if (hdr->span > bin_size || hdr->count * sizeof(*reloc) + sizeof(*hdr) > rel_size) {
		printf("MARBLE PRELINK: table/blob mismatch span=%llu bin=%lu count=%llu\n",
		    (unsigned long long)hdr->span, (unsigned long)bin_size,
		    (unsigned long long)hdr->count);
		return -1;
	}
	if (((uintptr_t)bin & (PAGE_SIZE - 1)) != 0) {
		printf("MARBLE PRELINK: blob is not page aligned (%p)\n", (void *)bin);
		return -1;
	}

	/*
	 * The blob has to live at hdr->base - every relocated pointer inside it
	 * names that address - but the pages must not stay provider-backed: the
	 * RAMDisk buffer is transient, and once it is released (boot173) the kext
	 * headers read back as zeros between this call and the kext checks.
	 * So take our own wired copy, then alias that copy at the fixed base.
	 */
	if (marble_prelink_copy == NULL) {
		vm_offset_t copy = 0;
		kern_return_t kr = kmem_alloc(kernel_map, &copy, hdr->span,
		    KMA_NONE, VM_KERN_MEMORY_BSD);
		if (kr != KERN_SUCCESS || copy == 0) {
			printf("MARBLE PRELINK: cannot allocate %llu bytes for the blob copy\n",
			    (unsigned long long)hdr->span);
			return -1;
		}
		memcpy((void *)copy, (const void *)bin, hdr->span);
		marble_prelink_copy = copy;
		printf("MARBLE PRELINK: blob copied to kernel memory at %p (%llu bytes)\n",
		    (void *)copy, (unsigned long long)hdr->span);
	}
	bin = (const uint8_t *)marble_prelink_copy;

	for (i = 0; i < hdr->span; i += PAGE_SIZE) {
		ppnum_t pn = pmap_find_phys(kernel_pmap, (vm_address_t)(bin + i));
		if (pn == 0) {
			printf("MARBLE PRELINK: blob page %llu has no physical page\n",
			    (unsigned long long)(i / PAGE_SIZE));
			return -1;
		}
		pmap_enter(kernel_pmap, (vm_map_address_t)(hdr->base + i), pn,
		    VM_PROT_READ | VM_PROT_WRITE | VM_PROT_EXECUTE,
		    VM_PROT_READ | VM_PROT_WRITE | VM_PROT_EXECUTE, 0, TRUE);
	}

	if (*(const uint32_t *)(uintptr_t)hdr->base != 0xfeedfacf) {
		printf("MARBLE PRELINK: no Mach-O header at %#llx (read %#x)\n",
		    (unsigned long long)hdr->base,
		    *(const uint32_t *)(uintptr_t)hdr->base);
		return -1;
	}

	marble_prelink_applied++;
	marble_prelink_hdr = hdr;
	marble_prelink_reloc_tab = (const struct marble_prelink_reloc *)(const void *)(rel + sizeof(*hdr));
	reloc = marble_prelink_reloc_tab;
	for (i = 0; i < hdr->count; i++) {
		uint64_t at = reloc[i].offset;
		if (at + sizeof(uint64_t) > hdr->span) {
			printf("MARBLE PRELINK: entry %llu outside the blob\n",
			    (unsigned long long)i);
			return -1;
		}
		*(uint64_t *)(uintptr_t)(hdr->base + at) = reloc[i].value + vm_kernel_slide;
		marble_prelink_applied++;
	}

	printf("MARBLE PRELINK: blob %#llx..%#llx, %llu pointers rewritten (slide %#lx)\n",
	    (unsigned long long)hdr->base,
	    (unsigned long long)(hdr->base + hdr->span),
	    (unsigned long long)marble_prelink_applied, (unsigned long)vm_kernel_slide);
	/* One writable-looking word from the first kext's GOT, as proof the
	 * rewrite landed somewhere real rather than in a copy. */
	printf("MARBLE PRELINK: first word at base %#x, patched sample %#llx\n",
	    *(const uint32_t *)(uintptr_t)hdr->base,
	    (unsigned long long)*(const uint64_t *)(uintptr_t)(hdr->base + 0x100));
	/* Two fields of corecrypto's header (__TEXT vmaddr / __TEXT_EXEC vmaddr).
	 * Offsets are blob-relative for delta = BLOB_BASE - 0xfffffff004dc8000.
	 * Expected after the loop: 0x4038480 and 0x48cc000. */
	/*
	 * The kernel's boot tables cover this range with a large block mapping, so
	 * a CPU that never ran pmap_enter keeps the old translation cached and
	 * reads zeros where we just wrote the kext headers (boot174: the validate
	 * check ran on cpu 1 and saw vmaddr 0).  Full flush on all cores.
	 */
	__asm__ volatile("dsb sy" ::: "memory");
	__asm__ volatile("tlbi vmalle1is" ::: "memory");
	__asm__ volatile("dsb sy" ::: "memory");
	__asm__ volatile("isb" ::: "memory");

	if (marble_prelink_applied >= 2) {
		extern void marble_class_probe(void);
		marble_class_probe();
	}
	printf("MARBLE PRELINK: probe text=%#llx exec=%#llx\n",
	    (unsigned long long)*(const uint64_t *)(uintptr_t)(hdr->base + 0x344b8),
	    (unsigned long long)*(const uint64_t *)(uintptr_t)(hdr->base + 0x345f0));

	/*
	 * DIAG: report exactly what this mapping looks like at setup time, and
	 * what the firmware provider thinks the plist is.  Printed twice (the
	 * shim call and bsd_init); the second copy is the one that lands in the
	 * visible part of the console, right below "pointers rewritten".
	 */
	{
		extern int marble_kernel_firmware_get(const char *path,
		    const uint8_t **data, size_t *size);
		extern void marble_log_sync(void);
		const uint8_t *plist = NULL;
		size_t plist_size = 0;
		const uint8_t *h = (const uint8_t *)(uintptr_t)hdr->base;
		const uint8_t *mh = h + 0x2c40;
		const uint8_t *km = h + 0x129b0;
		uint32_t ncmds, sizeofcmds, off, i;
		int rv;

		rv = marble_kernel_firmware_get("prelink.plist", &plist, &plist_size);
		printf("MARBLE PRELINK: DIAG plist rv=%d nb=%lu\n", rv,
		    (unsigned long)plist_size);
		ncmds = *(const uint32_t *)(const void *)(mh + 16);
		sizeofcmds = *(const uint32_t *)(const void *)(mh + 20);
		printf("MARBLE PRELINK: DIAG hdr magic=%#x ncmds=%u sizeofcmds=%u\n",
		    *(const uint32_t *)(const void *)mh, ncmds, sizeofcmds);
		off = 32;
		for (i = 0; i < ncmds && off + 8 <= sizeofcmds + 32; i++) {
			const uint8_t *lc = mh + off;
			uint32_t cmd = *(const uint32_t *)(const void *)lc;
			uint32_t cs = *(const uint32_t *)(const void *)(lc + 4);
			if (cmd == 0x19) {
				char nm[17];
				memcpy(nm, lc + 8, 16);
				nm[16] = 0;
				printf("MARBLE PRELINK: DIAG seg %s %#llx %#llx\n",
				    nm,
				    *(const unsigned long long *)(const void *)(lc + 24),
				    *(const unsigned long long *)(const void *)(lc + 32));
			}
			if (cs < 8) {
				break;
			}
			off += cs;
		}
		printf("MARBLE PRELINK: DIAG kmod name=%s addr=%#llx start=%#llx stop=%#llx\n",
		    (const char *)(const void *)(km + 16),
		    *(const unsigned long long *)(const void *)(km + 156),
		    *(const unsigned long long *)(const void *)(km + 180),
		    *(const unsigned long long *)(const void *)(km + 188));
		marble_log_sync();
	}
	return 0;
}

/*
 * M1: make the kernel's own prelink reader see the blob we mapped, and keep
 * that blob out of the VM's hands.
 *
 * KLDBootstrap asks getsectbynamefromheader() for __PRELINK_INFO,__info and
 * branches on its size: zero means "not prelinked, read kexts from the booter".
 * Our kernel's placeholder is exactly that zero, so the kexts we just mapped are
 * invisible.  Both call sites go through this shim, which returns a synthetic
 * section pointing at the plist that prelink_build.py pruned for our layout.
 *
 * The plist is served straight out of the provider's mapping: it stays valid
 * for the life of the kernel, and OSKext only reads it.
 */
const void *
marble_prelink_section(const void *orig)
{
	static kernel_section_t synthetic;
	const uint8_t *plist = NULL;
	size_t plist_size = 0;
	int on = 0;
	/*
	 * Both KLDBootstrap call sites go through this shim, so setup must happen
	 * exactly once.  Running it twice re-applied all the relocations and
	 * re-entered pmap_enter on pages the mapping already owned, which ended in
	 * machine_routines.c "Assertion failed: (vaddr & (PAGE_SIZE - 1)) == 0".
	 */
	static int setup_state;         /* 0 = untouched, 1 = ok, -1 = failed */

	PE_parse_boot_argn("marbleprelink", &on, sizeof(on));
	if (on != 1) {
		return orig;
	}
	if (setup_state == 0) {
		setup_state = (marble_prelink_setup() == 0) ? 1 : -1;
	}
	if (setup_state != 1) {
		return orig;
	}
	if (marble_kernel_firmware_get("prelink.plist", &plist, &plist_size) || !plist || !plist_size) {
		printf("MARBLE PRELINK: no prelink.plist in the RAMDisk\n");
		return orig;
	}
	memset(&synthetic, 0, sizeof(synthetic));
	memcpy(synthetic.segname, "__PRELINK_INFO", 15);   /* fields are zeroed */
	memcpy(synthetic.sectname, "__info", 7);
	synthetic.addr = (uint64_t)(uintptr_t)plist;
	synthetic.size = (uint64_t)plist_size;
	printf("MARBLE PRELINK: plist %lu bytes at %p served for __PRELINK_INFO,__info\n",
	    (unsigned long)plist_size, (void *)plist);
	return &synthetic;
}

/*
 * Does this address belong to the prelink blob?  OSKext marks every prelinked
 * kext's executable with osdata_phys_free() (OSKext.cpp:2048, !VM_MAPPED_KEXTS),
 * which hands the range back to the VM with ml_static_mfree().  Our blob is
 * RAMDisk-backed and mapped by the provider: freeing it would either assert on
 * the unaligned kext address (ApplePMGR sits at BLOB+0x2de80) or, worse, hand
 * pages that are still in use back to the allocator.
 */
int
marble_prelink_owns(const void *addr)
{
	uintptr_t a = (uintptr_t)addr;

	return a >= 0xfffffe0004004000ULL && a < 0xfffffe0007004000ULL;
}
