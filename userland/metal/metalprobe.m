// SPDX-License-Identifier: MIT
// One discovery per process. Only submit work on the expected native driver.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOKit/IOKitLib.h>
#import <objc/message.h>
#import <objc/runtime.h>
#include <mach-o/getsect.h>
#include <mach-o/ldsyms.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static FILE *result;
static void emit(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

static void emit(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vprintf(fmt, ap);
    va_end(ap);
    if (result) {
        va_start(ap, fmt);
        vfprintf(result, fmt, ap);
        va_end(ap);
        fflush(result);
    }
}

static void match(const char *name)
{
    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching(name));
    NSString *plugin = service ? CFBridgingRelease(IORegistryEntryCreateCFProperty(
        service, CFSTR("MetalPluginName"), kCFAllocatorDefault, 0)) : nil;
    emit("marblemetalprobe: match %s port=%#x plugin=%s\n", name, service,
         [plugin isKindOfClass:NSString.class] ? plugin.UTF8String : "-");
    if (service) IOObjectRelease(service);
}

// Loading the bundle manually is diagnostic only. Do this *after* failed discovery.
static void diagnose(void)
{
    NSBundle *bundle = [NSBundle bundleWithPath:@"/System/Library/Extensions/NativeAdrenoMetal.bundle"];
    NSError *error = nil;
    BOOL ok = [bundle loadAndReturnError:&error];
    emit("marblemetalprobe: manual bundle found=%d loaded=%d reason=%.140s\n",
         bundle != nil, ok, error ? error.description.UTF8String : "-");
}

static BOOL complete(id<MTLCommandBuffer> command, const char *stage)
{
    emit("marblemetalprobe: %s commit\n", stage);
    [command commit];
    [command waitUntilCompleted];
    emit("marblemetalprobe: %s status=%lu err=%.140s\n", stage, (unsigned long)command.status,
         command.error ? command.error.description.UTF8String : "-");
    return command.status == MTLCommandBufferStatusCompleted && !command.error;
}

enum { BufferBytes = 4096, Guard = 64, Canary = 0x39, Threads = 64 };

static BOOL blit_test(id<MTLDevice> device, id<MTLCommandQueue> queue)
{
    id<MTLBuffer> buffer = [device newBufferWithLength:BufferBytes options:MTLResourceStorageModeShared];
    if (!buffer.contents || buffer.length < BufferBytes) {
        emit("marblemetalprobe: blit missing CPU mapping\n");
        return NO;
    }
    memset(buffer.contents, Canary, BufferBytes);
    for (unsigned r = 0; r < 2; ++r) {
        const uint8_t value = r ? 0x54 : 0xab;
        id<MTLCommandBuffer> cb = [queue commandBuffer];
        id<MTLBlitCommandEncoder> enc = [cb blitCommandEncoder];
        emit("marblemetalprobe: r%u cb=%d blit=%d offset=%u bytes=%u value=%02x\n",
             r, cb != nil, enc != nil, Guard, BufferBytes - 2 * Guard, value);
        if (!enc) return NO;
        // Aligned ranges use the driver's GPU fill path. Reuse the buffer to detect stale data.
        [enc fillBuffer:buffer range:NSMakeRange(Guard, BufferBytes - 2 * Guard) value:value];
        [enc endEncoding];
        if (!complete(cb, r ? "r1" : "r0")) return NO;
        const uint8_t *bytes = buffer.contents;
        if (!bytes) return NO;
        unsigned bad = 0, guard = 0;
        for (unsigned i = 0; i < BufferBytes; ++i) {
            if (i < Guard || i >= BufferBytes - Guard) guard += bytes[i] != Canary;
            else bad += bytes[i] != value;
        }
        emit("marblemetalprobe: r%u readback first=%02x last=%02x bad=%u guard=%u\n",
             r, bytes[Guard], bytes[BufferBytes - Guard - 1], bad, guard);
        if (bad || guard) return NO;
    }
    return YES;
}

static BOOL compute_test(id<MTLDevice> device, id<MTLCommandQueue> queue)
{
    unsigned long length = 0;
    const uint8_t *mtlb = getsectiondata(&_mh_execute_header, "__TEXT", "__marble_mtlb", &length);
    emit("marblemetalprobe: compute metallib=%lu threads=%u\n", length, Threads);
    if (!mtlb || length < 4 || memcmp(mtlb, "MTLB", 4)) return NO;
    dispatch_data_t data = dispatch_data_create(mtlb, length, NULL, DISPATCH_DATA_DESTRUCTOR_DEFAULT);
    NSError *error = nil;
    id<MTLLibrary> lib = [device newLibraryWithData:data error:&error];
    id<MTLFunction> fn = [lib newFunctionWithName:@"marble_compute"];
    id<MTLComputePipelineState> pso = fn ? [device newComputePipelineStateWithFunction:fn error:&error] : nil;
    emit("marblemetalprobe: compute lib=%d fn=%d pso=%d err=%.120s\n", lib != nil, fn != nil,
         pso != nil, error ? error.description.UTF8String : "-");
    if (!pso || pso.maxTotalThreadsPerThreadgroup < Threads) return NO;
    id<MTLBuffer> buffer = [device newBufferWithLength:BufferBytes options:MTLResourceStorageModeShared];
    if (!buffer.contents || buffer.length < BufferBytes) return NO;
    memset(buffer.contents, Canary, BufferBytes);
    id<MTLCommandBuffer> cb = [queue commandBuffer];
    id<MTLComputeCommandEncoder> enc = [cb computeCommandEncoder];
    if (!enc) return NO;
    [enc setComputePipelineState:pso];
    [enc setBuffer:buffer offset:0 atIndex:0];
    [enc dispatchThreadgroups:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(Threads, 1, 1)];
    [enc endEncoding];
    if (!complete(cb, "compute")) return NO;
    const uint32_t *words = buffer.contents;
    if (!words) return NO;
    unsigned bad = 0, guard = 0;
    for (unsigned i = 0; i < Threads; ++i) bad += words[i] != ((i * 17u) ^ 0x725u);
    for (unsigned i = Threads; i < BufferBytes / sizeof(*words); ++i) guard += words[i] != 0x39393939u;
    emit("marblemetalprobe: compute readback first=%#x last=%#x bad=%u guard=%u\n",
         words[0], words[Threads - 1], bad, guard);
    return !bad && !guard;
}

static int probe(void)
{
    match("NativeAdrenoAccelerator");
    match("IOAcceleratorES");
    match("IOService");
    id<MTLDevice> device = MTLCreateSystemDefaultDevice();
    Class principal = NSClassFromString(@"NativeAdrenoMetalDevice");
    NSString *marker = principal ? [[NSBundle bundleForClass:principal]
        objectForInfoDictionaryKey:@"MarbleNativeMetal"] : nil;
    emit("marblemetalprobe: discovery marker=%s class=%s name=%.80s\n",
         marker.UTF8String ?: "-", device ? object_getClassName(device) : "nil",
         device ? device.name.UTF8String : "-");
    if (!device) {
        diagnose();
        return 1;
    }
    if (![marker isEqualToString:@"A725-8796-v1"] || strcmp(object_getClassName(device), "NMV2MetalDevice")) return 2;
    SEL portSel = sel_registerName("acceleratorPort");
    unsigned port = [device respondsToSelector:portSel] ? ((unsigned (*)(id, SEL))objc_msgSend)(device, portSel) : 0;
    emit("marblemetalprobe: acceleratorPort=%#x registryID=%#llx\n", port, (unsigned long long)device.registryID);
    if (!port) return 3;
    id<MTLCommandQueue> queue = [device newCommandQueue];
    emit("marblemetalprobe: queue=%s\n", queue ? object_getClassName(queue) : "nil");
    if (!queue || strcmp(object_getClassName(queue), "NMV2CommandQueue")) return 4;
    if (!blit_test(device, queue)) return 5;
    return compute_test(device, queue) ? 0 : 6;
}

int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    result = fopen("/tmp/marblemetal.txt", "w");
    emit("marblemetalprobe: native-v2 start pid=%d\n", getpid());
    @autoreleasepool {
        int rc = probe();
        emit("marblemetalprobe: native-v2 result=%d\n", rc);
        if (result) fclose(result);
        return rc;
    }
}
