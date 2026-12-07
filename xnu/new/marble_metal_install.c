/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/*
 * Stage the Metal plugin bundle into the iOS root.
 *
 * Metal's accelerator discovery is: IOServiceMatching("IOAcceleratorES") ->
 * read the service's MetalPluginName -> load
 * /System/Library/Extensions/<name>.bundle -> instantiate its principal class
 * with -initWithAcceleratorPort:.  The kernel half of that contract is in
 * iokit/Kernel/arm/MarbleGpu/MarbleAcceleratorES.cpp; this file puts the
 * bundle on disk, because the root image is built elsewhere and nothing in
 * this kernel's build can write into it.
 *
 * Why the kernel does it: the only window in which a file added after the
 * image was built can still matter for this boot is between the root being
 * mounted and load_init_program() starting launchd.  marble_gpu_boot_hook()
 * runs exactly there, next to the cache patch and the WPA staging.
 *
 * The bytes ride in the firmware blob (MARBLEFW1 entries "metal.bin" and
 * "metal.plist", packed by scripts/mkfwblob.py --metal), so replacing the
 * plugin never needs a kernel rebuild: rebuild the bundle, re-pack the blob,
 * boot.  marblemetal=0 disables the staging; a kernel built without the blob
 * entries just prints one line and carries on.
 */
#include <sys/param.h>
#include <sys/fcntl.h>
#include <sys/kauth.h>
#include <sys/namei.h>
#include <sys/vnode.h>
#include <sys/vnode_internal.h>
#include <sys/uio_internal.h>
#include <libkern/libkern.h>
#include <pexpert/pexpert.h>

#define MARBLE_METAL_BUNDLE \
	"/System/Library/Extensions/NativeAdrenoMetal.bundle"
#define MARBLE_METAL_BINARY MARBLE_METAL_BUNDLE "/NativeAdrenoMetal"
#define MARBLE_METAL_PLIST  MARBLE_METAL_BUNDLE "/Info.plist"
#define MARBLE_METAL_PROBE  "/usr/libexec/marblemetalprobe"
/* The launchd_cache_loader replacement that runs the probe; its own code
 * execs argv[0].real, so overwriting this path is safe by construction. */
#define MARBLE_METAL_SHIM   "/usr/libexec/launchd_cache_loader"

extern int marble_kernel_firmware_get(const char *path, const uint8_t **data,
    size_t *size);

/* Defined in bsd/vfs/kpi_vfs.c; not exported through a public header. */
extern int vn_mkdir(struct vnode *dvp, struct vnode **vpp,
    struct nameidata *ndp, struct vnode_attr *vap, vfs_context_t ctx);

static int
marble_metal_write_file(const char *path, const void *data, size_t length,
    unsigned mode, vfs_context_t ctx)
{
	vnode_t vp = NULLVP;
	const char *bytes = data;
	size_t done = 0;
	int resid;
	int error;

	error = vnode_open(path, O_WRONLY | O_CREAT | O_TRUNC, (int)mode, 0,
	    &vp, ctx);
	if (error) {
		return error;
	}
	while (done < length) {
		size_t chunk = length - done;

		if (chunk > 0x8000) {
			chunk = 0x8000;
		}
		resid = 0;
		error = vn_rdwr(UIO_WRITE, vp, (caddr_t)(bytes + done),
		    (int)chunk, (off_t)done, UIO_SYSSPACE, IO_SYNC,
		    kauth_cred_get(), &resid, current_proc());
		if (error || resid != 0) {
			if (error == 0) {
				error = EIO;
			}
			break;
		}
		done += chunk;
	}
	vnode_close(vp, FWASWRITTEN, ctx);
	return error;
}

/*
 * mkdir(2) for one path component.  There is no vfs_mkdir() in this tree, so
 * this is the same namei + vn_mkdir sequence mkdir1at() uses, without the
 * per-component authorization (we are the kernel, and the only directory we
 * create is the bundle itself).  An existing directory is success.
 */
static int
marble_metal_mkdir(const char *path, vfs_context_t ctx)
{
	struct nameidata nd;
	struct vnode_attr va;
	struct vnode *dvp;
	struct vnode *vp;
	int error;

	NDINIT(&nd, CREATE, OP_MKDIR, LOCKPARENT, UIO_SYSSPACE,
	    CAST_USER_ADDR_T(path), ctx);
	nd.ni_cnd.cn_flags |= WILLBEDIR;
	nd.ni_flag = NAMEI_COMPOUNDMKDIR;

	error = namei(&nd);
	if (error) {
		return error;
	}
	dvp = nd.ni_dvp;
	vp = nd.ni_vp;
	if (vp != NULLVP) {
		vnode_put(vp);
		nameidone(&nd);
		vnode_put(dvp);
		return 0;
	}

	VATTR_INIT(&va);
	VATTR_SET(&va, va_type, VDIR);
	VATTR_SET(&va, va_mode, 0755);
	error = vn_mkdir(dvp, &vp, &nd, &va, ctx);
	if (vp != NULLVP) {
		vnode_put(vp);
	}
	nameidone(&nd);
	vnode_put(dvp);
	return error;
}

int
marble_metal_install(void)
{
	const uint8_t *binary = NULL;
	const uint8_t *plist = NULL;
	const uint8_t *probe = NULL;
	const uint8_t *shim = NULL;
	size_t binary_length = 0;
	size_t plist_length = 0;
	size_t probe_length = 0;
	size_t shim_length = 0;
	vfs_context_t ctx;
	int enabled = 1;
	int mkdir_error;
	int binary_error;
	int plist_error;
	int probe_error = 0;
	int shim_error = 0;

	(void)PE_parse_boot_argn("marblemetal", &enabled, sizeof(enabled));
	if (enabled != 1) {
		return 0;
	}

	if (marble_kernel_firmware_get("metal.bin", &binary, &binary_length) ||
	    marble_kernel_firmware_get("metal.plist", &plist, &plist_length) ||
	    !binary || !plist || !binary_length || !plist_length) {
		printf("MARBLE METAL: no plugin payload in the firmware blob\n");
		return 0;
	}

	ctx = vfs_context_create(NULL);
	mkdir_error = marble_metal_mkdir(MARBLE_METAL_BUNDLE, ctx);
	if (mkdir_error) {
		printf("MARBLE METAL: cannot create %s (%d)\n",
		    MARBLE_METAL_BUNDLE, mkdir_error);
		vfs_context_rele(ctx);
		return mkdir_error;
	}

	/* The probe asks Metal for a device once per boot; without it nothing in
	 * this system ever starts the accelerator discovery. */
	if (marble_kernel_firmware_get("metalprobe.bin", &probe, &probe_length) == 0 &&
	    probe && probe_length) {
		probe_error = marble_metal_write_file(MARBLE_METAL_PROBE, probe,
		    probe_length, 0755, ctx);
	}

	if (marble_kernel_firmware_get("shim.bin", &shim, &shim_length) == 0 &&
	    shim && shim_length) {
		shim_error = marble_metal_write_file(MARBLE_METAL_SHIM, shim,
		    shim_length, 0755, ctx);
	}

	binary_error = marble_metal_write_file(MARBLE_METAL_BINARY, binary,
	    binary_length, 0755, ctx);
	plist_error = marble_metal_write_file(MARBLE_METAL_PLIST, plist,
	    plist_length, 0644, ctx);
	vfs_context_rele(ctx);

	printf("MARBLE METAL: plugin staged binary=%d plist=%d probe=%d shim=%d bytes=%u/%u/%u/%u\n",
	    binary_error, plist_error, probe_error, shim_error, (unsigned)binary_length,
	    (unsigned)plist_length, (unsigned)probe_length, (unsigned)shim_length);
	return (binary_error == 0 && plist_error == 0) ? 0 : (binary_error ?
	    binary_error : plist_error);
}
