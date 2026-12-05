/* SPDX-License-Identifier: BSD-2-Clause-Patent */
/*
 * Payload for the station daemon that runs in iOS userspace.
 *
 * The kernel side (bsd/dev/sweet_ufs.c) owns the write itself: it runs from
 * the board setup path, i.e. after the root is mounted and before
 * load_init_program() starts launchd, which is the only window in which a job
 * that did not exist at build time can still run in this same boot.
 *
 * This file only hands over the bytes: the daemon image that is linked into
 * the bundle (src/nw_supplicant_ios.bin through the generated assembly blob)
 * and the launchd job description for it. Keeping the direction kernel ->
 * bundle means the archive gains no new XNU import.
 */
#include <stddef.h>
#include <stdint.h>

/* The images under src/, embedded by the generated assembly blobs. */
extern const uint8_t nw_supplicant_ios_image[];
extern const uint8_t nw_supplicant_ios_image_end[];
extern const uint8_t nw_station_shim_ios_image[];
extern const uint8_t nw_station_shim_ios_image_end[];

static const char nw_wpa_job_text[] =
    "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
    "<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" "
    "\"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">\n"
    "<plist version=\"1.0\">\n"
    "<dict>\n"
    "\t<key>Label</key>\n"
    "\t<string>org.sweet.sweetwpa</string>\n"
    "\t<key>ProgramArguments</key>\n"
    "\t<array>\n"
    "\t\t<string>/usr/libexec/sweetwpa</string>\n"
    "\t\t<string>-D</string>\n"
    "\t\t<string>sheng</string>\n"
    "\t\t<string>-i</string>\n"
    "\t\t<string>wlan0</string>\n"
    "\t\t<string>-s</string>\n"
    "\t</array>\n"
    "\t<key>RunAtLoad</key>\n"
    "\t<true/>\n"
    "\t<key>KeepAlive</key>\n"
    "\t<true/>\n"
    "\t<key>ThrottleInterval</key>\n"
    "\t<integer>5</integer>\n"
    "</dict>\n"
    "</plist>\n";

/* The daemon refuses to start without a configuration file (it prints its
 * usage), and the control interface directory must exist for the same reason. */
/* Only settings this build actually compiled in. The network itself is added
 * by the control frontend, and "update_config" is absent because the daemon is
 * built with CONFIG_NO_CONFIG_WRITE -- an unknown field is a parse error, which
 * is what attempt 104 reported as "Line 5: unknown global field". */
static const char nw_wpa_config_text[] =
    "# Network management is done by the control frontend.\n"
    "ap_scan=1\n";

/* Read by xnu/sweet_wifi_runtime.c: once the daemon is on disk the kernel-side
 * scan/join responder yields the control port to it, because the port accepts
 * one client at a time and the daemon is the better client. */
static int nw_wpa_staged;

static const void *
nw_wpa_image(const uint8_t *image, const uint8_t *end, size_t *length)
{
	size_t size = image && end > image ? (size_t)(end - image) : 0;

	if (size < 4096u || size > (4u << 20) || !image ||
	    image[0] != 0xcf || image[1] != 0xfa ||
	    image[2] != 0xed || image[3] != 0xfe) {
		if (length) *length = 0;
		return NULL;
	}
	if (length) *length = size;
	return image;
}

const void *
nw_wpa_binary_image(size_t *length)
{
	return nw_wpa_image(nw_supplicant_ios_image,
	    nw_supplicant_ios_image_end, length);
}

/* Runs in place of the early boot loader: starts the daemon and hands the boot
 * back to the loader it replaced. */
const void *
nw_wpa_shim_image(size_t *length)
{
	return nw_wpa_image(nw_station_shim_ios_image,
	    nw_station_shim_ios_image_end, length);
}

const char *
nw_wpa_station_config(size_t *length)
{
	if (length) *length = sizeof(nw_wpa_config_text) - 1u;
	return nw_wpa_config_text;
}

const char *
nw_wpa_job_description(size_t *length)
{
	if (length) *length = sizeof(nw_wpa_job_text) - 1u;
	return nw_wpa_job_text;
}

void
nw_wpa_set_staged(int staged)
{
	nw_wpa_staged = staged ? 1 : 0;
}

int
nw_wpa_is_staged(void)
{
	return nw_wpa_staged;
}
