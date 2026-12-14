// SPDX-License-Identifier: BSD-2-Clause-Patent
// Zero-Vulkan arm64e PAC boundary between NativeMetal Rust core and macOS 27.3 ObjC++ / system libs.
// Matches PATCH/gpu-debug/NATIVE_METAL_V2_LINK_CONTRACT.md Section 4.
#include <ptrauth.h>
#include <TargetConditionals.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unwind.h>
#include <mach-o/dyld.h>

// NOTE: Rust objects are compiled for `aarch64-apple-darwin` (unsigned function pointers),
// while macOS 27.3 arm64e ObjC++/libsystem expects `IA` key discriminator 0 signed pointers.
// Using `ptrauth_auth_and_resign` on unsigned Rust pointers would fault immediately, so
// strip-then-sign is required at this explicit non-PAC -> PAC boundary.
#define NMB_STRIP(f) ptrauth_strip((void *)(f), ptrauth_key_function_pointer)
#define NMB_SIGN(f) ptrauth_sign_unauthenticated(NMB_STRIP(f), ptrauth_key_function_pointer, 0)

// ---- Rust -> C: indirect branch stripping trampolines (used by scripts/rust-pac-rewrite.py) ----
// D2-P0.1: Copy into AAPCS64 intra-procedure scratch register x16 (IP0) before `xpaci` so we
// NEVER mutate callee-saved x19..x29 (or any caller-retained signed pointer register) in place!
#define NMB_CALL(n)                                                                           \
    __attribute__((naked, used, visibility("default"))) void nmb_pac_call_x##n(void) {        \
        __asm__ volatile("mov x16, x" #n "\n\txpaci x16\n\tbr x16");                          \
    }
#define NMB_CALL_X16                                                                          \
    __attribute__((naked, used, visibility("default"))) void nmb_pac_call_x16(void) {         \
        __asm__ volatile("xpaci x16\n\tbr x16");                                              \
    }
NMB_CALL(0)  NMB_CALL(1)  NMB_CALL(2)  NMB_CALL(3)  NMB_CALL(4)  NMB_CALL(5)  NMB_CALL(6)  NMB_CALL(7)  NMB_CALL(8)  NMB_CALL(9)
NMB_CALL(10) NMB_CALL(11) NMB_CALL(12) NMB_CALL(13) NMB_CALL(14) NMB_CALL(15) NMB_CALL_X16 NMB_CALL(17) NMB_CALL(18) NMB_CALL(19)
NMB_CALL(20) NMB_CALL(21) NMB_CALL(22) NMB_CALL(23) NMB_CALL(24) NMB_CALL(25) NMB_CALL(26) NMB_CALL(27) NMB_CALL(28) NMB_CALL(29)

// ---- Explicit helper for ObjC++ -> Rust completion / retirement callbacks (Contract 4) ----
void *nmb_pac_sign_fn(void *fn) {
    return fn ? NMB_SIGN(fn) : NULL;
}

// ---- C -> Rust: standard C runtime imports renamed via llvm-objcopy ----
int nmb_pac_pthread_create(pthread_t *thread, const pthread_attr_t *attr, void *start, void *arg) {
    return pthread_create(thread, attr, (void *(*)(void *))NMB_SIGN(start), arg);
}
void nmb_pac_tlv_atexit(void *destructor, void *object) {
    _tlv_atexit((void (*)(void *))NMB_SIGN(destructor), object);
}
int nmb_pac_atexit(void *function) {
    return atexit((void (*)(void))NMB_SIGN(function));
}
extern int __cxa_atexit(void (*function)(void *), void *argument, void *shared_object);
int nmb_pac_cxa_atexit(void *function, void *argument, void *shared_object) {
    return __cxa_atexit((void (*)(void *))NMB_SIGN(function), argument, shared_object);
}
void nmb_pac_dyld_register_func_for_add_image(void *function) {
    _dyld_register_func_for_add_image((void (*)(const struct mach_header *, intptr_t))NMB_SIGN(function));
}
_Unwind_Reason_Code nmb_pac_Unwind_Backtrace(void *trace, void *context) {
    return _Unwind_Backtrace((_Unwind_Trace_Fn)NMB_SIGN(trace), context);
}
void *nmb_pac_dlsym(void *handle, const char *name) {
    // Defense-in-depth: refuse any Vulkan/Turnip loader lookup in NativeAdrenoMetalV2.
    if (name && (!strcmp(name, "vkGetInstanceProcAddr") || !strcmp(name, "vk_icdGetInstanceProcAddr"))) {
        return NULL;
    }
    return dlsym(handle, name);
}

#if defined(__APPLE__) && TARGET_OS_IPHONE
// iOS SDK does not ship IOKit.tbd; resolve IOKit symbols dynamically from the dyld shared cache
// using Clang-compiled arm64e PAC wrappers so Rust invokes them with direct `bl` instructions.
typedef int (*nm_fn_IOServiceOpen)(uint32_t, uint32_t, uint32_t, uint32_t *);
typedef int (*nm_fn_IOServiceClose)(uint32_t);
typedef int (*nm_fn_IOConnectCallStructMethod)(uint32_t, uint32_t, const void *, size_t, void *, size_t *);
typedef int (*nm_fn_IOConnectMapMemory64)(uint32_t, uint32_t, uint32_t, uint64_t *, uint64_t *, uint32_t);
typedef int (*nm_fn_IOConnectUnmapMemory64)(uint32_t, uint32_t, uint32_t, uint64_t);

static pthread_once_t g_nm_ios_iokit_once = PTHREAD_ONCE_INIT;
static nm_fn_IOServiceOpen g_nm_IOServiceOpen = NULL;
static nm_fn_IOServiceClose g_nm_IOServiceClose = NULL;
static nm_fn_IOConnectCallStructMethod g_nm_IOConnectCallStructMethod = NULL;
static nm_fn_IOConnectMapMemory64 g_nm_IOConnectMapMemory64 = NULL;
static nm_fn_IOConnectUnmapMemory64 g_nm_IOConnectUnmapMemory64 = NULL;

static void nm_ios_iokit_init(void) {
    void *h = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_LAZY | RTLD_LOCAL);
    if (!h) h = RTLD_DEFAULT;
    g_nm_IOServiceOpen = (nm_fn_IOServiceOpen)dlsym(h, "IOServiceOpen");
    g_nm_IOServiceClose = (nm_fn_IOServiceClose)dlsym(h, "IOServiceClose");
    g_nm_IOConnectCallStructMethod = (nm_fn_IOConnectCallStructMethod)dlsym(h, "IOConnectCallStructMethod");
    g_nm_IOConnectMapMemory64 = (nm_fn_IOConnectMapMemory64)dlsym(h, "IOConnectMapMemory64");
    g_nm_IOConnectUnmapMemory64 = (nm_fn_IOConnectUnmapMemory64)dlsym(h, "IOConnectUnmapMemory64");
}

static uint32_t g_nm_accel_service = 0;
static uint32_t g_nm_owning_task = 0;
static pthread_mutex_t g_nm_row_mutex = PTHREAD_MUTEX_INITIALIZER;
static uint32_t g_nm_row_seq = 0;

int nm_ios_IOServiceOpen(uint32_t service, uint32_t owning_task, uint32_t open_type, uint32_t *connect) {
    pthread_once(&g_nm_ios_iokit_once, nm_ios_iokit_init);
    if (service != 0 && open_type == 0x4147u) {
        g_nm_accel_service = service;
        g_nm_owning_task = owning_task;
    }
    return g_nm_IOServiceOpen ? g_nm_IOServiceOpen(service, owning_task, open_type, connect) : -536870201;
}

void nm_ios_log_error_row(const char *msg) {
    if (!msg || !msg[0] || !g_nm_accel_service || !g_nm_IOServiceOpen) return;
    const char *prog = getprogname();
    if (!prog) prog = "?";
    unsigned base = 38u, span = 10u;
    if (!strcmp(prog, "backboardd")) { base = 0u; span = 8u; }
    else if (strstr(prog, "WebKit")) { base = 8u; span = 12u; }
    else if (strstr(prog, "Safari")) { base = 20u; span = 6u; }
    else if (strstr(prog, "Books")) { base = 26u; span = 6u; }
    else if (strstr(prog, "Photo") || strstr(prog, "Slide") || strstr(prog, "media")) { base = 32u; span = 6u; }
    pthread_mutex_lock(&g_nm_row_mutex);
    const unsigned idx = g_nm_row_seq++;
    unsigned row = base + (idx % span);
    char line[96];
    snprintf(line, sizeof(line), "%.12s#%u:%s", prog, idx, msg);
    uint32_t dummy = 0;
    (void)g_nm_IOServiceOpen(g_nm_accel_service, g_nm_owning_task, 0x4147C000u | (row & 0x3fu), &dummy);
    const size_t len = strlen(line);
    for (size_t i = 0; i < len; i += 2u) {
        unsigned c0 = (unsigned)(unsigned char)line[i] & 0x7fu;
        unsigned c1 = (i + 1u < len) ? ((unsigned)(unsigned char)line[i + 1u] & 0x7fu) : 0u;
        if (c0 < 0x20u) c0 = ' ';
        if (c1 && c1 < 0x20u) c1 = ' ';
        (void)g_nm_IOServiceOpen(g_nm_accel_service, g_nm_owning_task,
                                 0x41478000u | (c0 << 7u) | c1, &dummy);
    }
    pthread_mutex_unlock(&g_nm_row_mutex);
}

int nm_ios_IOServiceClose(uint32_t connect) {
    pthread_once(&g_nm_ios_iokit_once, nm_ios_iokit_init);
    return g_nm_IOServiceClose ? g_nm_IOServiceClose(connect) : -536870201;
}

static uint32_t g_nm_tunnel_connect = 0;
static uint32_t g_nm_tunnel_selector = 0;
static int g_nm_tunnel_valid = 0;

int nm_ios_IOConnectCallStructMethod(uint32_t connect, uint32_t selector, const void *in_buf, size_t in_cnt,
                                     void *out_buf, size_t *out_cnt) {
    pthread_once(&g_nm_ios_iokit_once, nm_ios_iokit_init);
    int kr = g_nm_IOConnectCallStructMethod
        ? g_nm_IOConnectCallStructMethod(connect, selector, in_buf, in_cnt, out_buf, out_cnt)
        : -536870201;
    if (kr == 0 && connect != 0 && in_buf != NULL && in_cnt >= 8u) {
        uint32_t hdr[2];
        memcpy(hdr, in_buf, sizeof(hdr));
        if (hdr[0] == 0x4e544e4cu && hdr[1] != 0xffffffffu) {
            g_nm_tunnel_connect = connect;
            g_nm_tunnel_selector = selector;
            g_nm_tunnel_valid = 1;
        }
    }
    return kr;
}

void nm_ios_report_metadata(const char *text) {
    if (!text || !g_nm_tunnel_valid || !g_nm_IOConnectCallStructMethod) return;
    struct {
        uint32_t magic;
        uint32_t method;
        uint64_t handle;
        uint32_t bytes;
        uint32_t reserved;
        char text[64];
    } req;
    memset(&req, 0, sizeof(req));
    req.magic = 0x4e544e4cu;
    req.method = 9u; /* NativeAdrenoMethodSetMetadata */
    size_t n = strlen(text);
    if (n > sizeof(req.text)) n = sizeof(req.text);
    req.bytes = (uint32_t)n;
    memcpy(req.text, text, n);
    (void)g_nm_IOConnectCallStructMethod(g_nm_tunnel_connect, g_nm_tunnel_selector,
                                         &req, sizeof(req), NULL, NULL);
}

int nm_ios_IOConnectMapMemory64(uint32_t connect, uint32_t memory_type, uint32_t into_task,
                                uint64_t *at_address, uint64_t *of_size, uint32_t options) {
    pthread_once(&g_nm_ios_iokit_once, nm_ios_iokit_init);
    return g_nm_IOConnectMapMemory64
        ? g_nm_IOConnectMapMemory64(connect, memory_type, into_task, at_address, of_size, options)
        : -536870201;
}

int nm_ios_IOConnectUnmapMemory64(uint32_t connect, uint32_t memory_type, uint32_t from_task,
                                  uint64_t at_address) {
    pthread_once(&g_nm_ios_iokit_once, nm_ios_iokit_init);
    return g_nm_IOConnectUnmapMemory64
        ? g_nm_IOConnectUnmapMemory64(connect, memory_type, from_task, at_address)
        : -536870201;
}
#endif
