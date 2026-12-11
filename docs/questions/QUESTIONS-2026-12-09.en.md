# Question: what does Turnip's Darwin backend (`tu_knl_darwin.cc`) expect from our kernel?

> Written 2026-12-09 00:40. Full evidence chain below; the questions are in the last section.
> Everything here comes from on-device ring logs, not guesswork — where I am guessing, I say so.

---

## 1. What this project is (30 seconds)

Run the **iPhone X iOS 16.7.16 userland** on a **Redmi Note 12 Turbo** (Snapdragon 7+ Gen 2, Adreno 725):

- Kernel: our own build of XNU 8796 (the iOS 16 generation), `xnu_target=ios`, booted **RAM-only**
  via `fastboot boot` — no partition is written;
- Boot: hand-written bare-metal shim plus our own device tree;
- Userland: the phone's HFS+ root volume; launchd reaches SpringBoard, the UI runs on CPU rendering;
- Current work: **give Metal a real GPU**.

## 2. What already works (all with on-device evidence)

| Step | State | Evidence (ring line) |
|---|---|---|
| Apple's 13-kext GPU closure loads and starts | ✅ | `MARBLE KEXT: OK com.apple.iokit.IOGPUFamily validate passed` |
| Kernel publishes an `IOAcceleratorES` service | ✅ | `MarbleGPU: accelerator service publishes IOClass=IOAcceleratorES` |
| Metal matches the service and reads `MetalPluginName` | ✅ | `MARBLE MATCH: asked <IOProviderClass=IOAcceleratorES>` |
| Metal loads our plugin bundle by itself | ✅ | `type 0x4d000001` appears before the probe's manual `-load` |
| `MTLCreateSystemDefaultDevice` returns a device | ✅ | `MTLCreateSystemDefaultDevice -> device name=Marble Adreno 725` |
| `newCommandQueue` | ✅ | `newCommandQueue -> queue (MarbleCommandQueue)` |
| Kernel GPU stack (GMU/GX/CP/ZAP) comes up | ✅ | `GMU initialization result=0`, `checkpoint=53/54 status=0` |
| Turnip (`libvulkan_freedreno.dylib`) is staged and `dlopen`s | ✅ | `turnip dlopen -> ok` |

**This Turnip build is the Darwin one**: `otool -L` shows it links `IOKit`, `CoreGraphics`,
`QuartzCore` and `Metal`, and it contains these strings:

```
Found the NativeAdreno kernel client.
NativeAdreno: could not open the kernel client (%d)
NativeAdreno: tu_physical_device_init failed (%d)
IOServiceOpen(%s, 0x%x) failed: 0x%x
IOConnectMapMemory64 failed: 0x%x
NativeAdreno query failed: 0x%x
NativeAdreno contract: device_flags=0x%x params_flags=0x%x cached_coherent=%u
                      clock_status=0x%x/0x%x ticks=%llu/%llu calibrated=%u
NativeAdreno BO cache: ...
```

In other words: **someone upstream already wrote a NativeAdreno backend for Turnip, and it talks
through an IOKit user client — not `/dev/dri`, not `/dev/kgsl-3d0`.**

## 3. The exact blocker (one line)

```
TU: error: ../../.cache/mesa-work/src/freedreno/vulkan/tu_knl_darwin.cc:276:
  IOServiceOpen(IOAcceleratorES, 0x4147) failed: 0xe00002c7 (VK_ERROR_INITIALIZATION_FAILED)
TU: error: NativeAdreno: could not open the kernel client (-3)
```

`vkEnumeratePhysicalDevices` then returns `ERROR_INITIALIZATION_FAILED`; the bridge writes that
sentence to `/private/var/tmp/marble-bridge.txt` and we read it back.

**`0x4147` is `'A'<<8 | 'G'`, i.e. "AG".** Our kernel's `newUserClient` currently allows only
`type == 1` and `type == 0x08000001`; everything else gets `kIOReturnUnsupported`
(= `0xe00002c7`). So this is **not a missing device node — it is a type whitelist**. Allowing
`0x4147` gets past it.

Past that point we are facing the real ABI: a series of selectors on that user client.

## 4. Our kernel side today

- Service class `NativeAdrenoAccelerator : IOService`; `matchPropertyTable` answers
  `IOClass == "IOAcceleratorES"`;
- Connection class `NativeAdrenoAcceleratorClient : IOUserClient`; its `externalMethod`
  **records only**: it logs the selector, scalar inputs/outputs and the first 64 bytes of any
  structure input, then answers `kIOReturnSuccess` (structure output zero-filled);
- So we can see the call sequence but not the meaning of each selector.

Call types observed so far (from Metal's own path, not from Turnip):
`0x4d000002 / 0x4d000011 / 0x08000001 / 0x4d000012 / 0x4d000041`.

## 5. My questions

1. **What is the ABI of `tu_knl_darwin.cc`?** After `IOServiceOpen(..., 0x4147)` succeeds, which
   selectors does it call, in what order, with how many scalar inputs/outputs, and what structure
   layouts?
2. **`NativeAdrenoAbiDeviceInfo`** — the 64-byte structure we see requested — what are its fields?
   Turnip reads `device_flags / params_flags / cached_coherent / clock_status / ticks / calibrated`
   out of it (see the `NativeAdreno contract:` format string above).
3. **Memory**: which memory-type number does this ABI pass to `IOConnectMapMemory64`, and what is
   the handle semantics? Are BO alloc/mmap/free three selectors, or one selector with an opcode?
4. **Submission**: what are the submit / queue / fence selectors and their semantics? Is the fence
   a timestamp or a 64-bit counter?
5. **Where can this file be seen?** Is it a UniXNU branch, an ios-sweet patch, or some public repo?
   With a link I can implement it directly instead of reverse-engineering.
6. **The other direction**: if the source is not obtainable, would you rather put a shim in
   userland (intercept `IOServiceOpen` / `IOConnectCallMethod` and translate the ABI into the
   kernel interface we already know), instead of guessing struct layouts inside the kernel?
   Which do you prefer?

## 6. Constraints (boundary conditions for any answer)

- No Apple private headers and no symbol table for this private ABI; only on-device observation
  (ring logs plus structure hexdumps);
- The kernel is our own XNU build — we can add or change IOService / IOUserClient freely;
- The userland (iOS 16.7.16 Metal, and this Turnip dylib) **cannot be rebuilt**, only replaced or
  shimmed;
- The goal is not a benchmark score: it is real GPU rendering after `MTLCreateSystemDefaultDevice`.
