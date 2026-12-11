# Open Questions — Bringing up Metal on a Custom XNU Kernel (iOS 16.7 userland)

These are the questions I could not answer from the evidence I have. Each one lists
the facts I already established, so nothing needs re-deriving from scratch.

**Context in one paragraph.** I run a custom XNU kernel on a Snapdragon phone
(Adreno 725 GPU), with an iOS 16.7 userland on top. The GPU itself already works at
the register level (a kernel driver talks to the Adreno via its PM4 rings). What is
missing is that `MTLCreateSystemDefaultDevice()` does not return a device, so the
UI still renders in software. I am trying to find out which mechanism that call is
actually supposed to use on this OS version, and what the smallest correct
implementation would be.

---

## Q1. How does `MTLCreateSystemDefaultDevice()` find a driver on iOS 16.7?

**Facts (measured on device, not inferred):**

1. The kernel registers four services — `IOAcceleratorES`, `IOAccelerator`,
   `AGXAccelerator`, `IOGPU` — each carrying
   `MetalPluginName=NativeAdrenoMetal` and
   `MetalPluginClassName=NativeAdrenoMetalDevice`.
2. The kernel logs **every** IORegistry match request. Over a full boot there were
   69 requests, and **none of them came from Metal** (`IOServiceMatching` requests
   came from my own probe, launchd, and driver matching only).
3. My probe calls `MTLCreateSystemDefaultDevice()` and gets **nil**, while triggering
   **no match request at all**.
4. In the same boot, CoreAnimation/backboardd *does* find the service:
   `AGXAccelerator open by backboardd (type 1)`, then drives it with the Apple AGX
   selector ABI.

**Questions:**

- Does iOS 16.7 Metal simply not consult IORegistry? What is its device-creation path —
  `MGGetBoolAnswer`, `IOAccelDeviceCreate`, a fixed bundle path, a handshake with
  `MTLCompilerService`, something else?
- If it is a fixed bundle name (e.g. `/System/Library/Extensions/AGXMetalA11.bundle`),
  I already staged my own plugin under exactly that name; the bundle is visible from the
  same process (`access()` succeeds), and the call is **still** nil. What else is
  required — code signature, entitlements, principal class name, specific `Info.plist`
  keys?
- Is it possible that Metal requires the service to actually *be* an `AGXAccelerator`
  metaclass instance, rather than merely publishing that string as a property? If so,
  is there any way short of renaming the class (which panics here — see Q2)?

---

## Q2. Does my "property impersonates class name" change carry known risks?

Renaming my class to `IOAcceleratorES` / `AGXAccelerator` panics at boot
(`OSMetaClass` duplicate: both names are already taken as kernel symbol aliases in
this build). So instead I modified service lookup:

```cpp
// IOService::copyExistingServices(): when class-name enumeration yields nothing,
// fall back to a property match.
if (!ctx.result) {
    // IOPropertyMatch { IOClass: <the requested name> }
    IOService::gMetaClass.applyToInstances(instanceMatch, &actx);
}
```

Result: `IOServiceGetMatchingService("AGXAccelerator")` now returns my service
(verified on device).

**Questions:**

- Any known downside of this property fallback for *driver* matching
  (IOCatalogue personalities)? It only runs when the class-name lookup produced zero
  results — is that narrow enough to be safe?

---

## Q3. Semantics of the AGX selectors backboardd uses (I only have the shapes)

Measured sequence, identical for every connection:

| selector | in | out |
|---|---|---|
| 2 | — | 536 bytes |
| 0 | — | 64 bytes |
| 4 | — | 32 bytes |
| 33 | 2 scalars, e.g. `(0x4724e400, 0x4e200)` | — |
| 34 | 2 scalars, e.g. `(0xd8, 0x2)` | — |

After answering all of them with success, one boot shows `sel=33` 30 times and
`sel=34` 84 times — the client keeps submitting rather than initialising once.

**Questions:**

- What are these five selectors in Apple's `IOAcceleratorES` / AGX ABI?
  (My guesses: 2 = accelerator/shared-memory layout, 0 = device info, 4 = capabilities
  or version, 33 = command submission, 34 = object create/destroy.)
- Is any layout for the 536 / 64 / 32-byte structures publicly known?
  (`AGXAccelerator` is not in the kernelcache, and Apple never published it.)
- Are the two scalars of `sel=33` a **GPU VA + length**, or a **user VA requiring
  `copyin`**? Can an IOKit scalar method carry a user pointer at all, or must that go
  through `IOConnectCallStructMethod`'s `structureInput`? If the latter, why would this
  client use scalars?

---

## Q4. Ranking of reverse-engineering paths (what I tried, and why it stopped)

1. **Runtime structure dump** — impossible: the client **never uses structure input at
   all** (zero `structureInput` on every call), so there is no payload to reverse.
2. **The A11 Metal driver itself** — `/System/Library/Extensions/AGXMetalA11.bundle/ds.g10p`
   was extracted intact from the device's HFSX volume (1,156,640 bytes), but its header
   is `LPPM` (an Apple private container), not Mach-O.
3. **dyld shared cache** — present in the cryptex (`dyld_shared_cache_arm64` plus
   `.01/.02/.03`); I can read and disassemble by VA, but `IOAcceleratorES` has **no local
   symbol** in the IOKit image (that image exposes only 53 local symbols).

**Questions:**

- What is the `LPPM` container? Is it a known compression/encryption wrapper, and is
  there a known way to unwrap it?
- Without symbols, is there a more reliable way to locate the `IOAcceleratorES` client
  inside IOKit's `__TEXT` than scanning for `IOConnectCallStructMethod` call sites and
  immediates — e.g. ObjC class-name strings, `__objc_classlist`, selector-string clusters?
- Is there an existing tool that exports a **single image from an iOS 16 shared cache as
  a standalone Mach-O** (Linux or macOS)? That single step is what blocks disassembly.

---

## Q5. Should I change architecture entirely?

Two mutually exclusive routes:

- **Route A (current):** implement Apple's AGX accelerator ABI in the kernel so that
  CoreAnimation drives it directly. Pro: no dependency on Metal's plugin mechanism.
  Con: ABI unknown, and the full implementation is large (memory management,
  submission, fences).
- **Route B:** get **Metal to load my own plugin**. A public project does exactly this on
  iOS 17/18; its 18 selectors are a private plugin↔kernel protocol, unrelated to Apple's
  ABI. Pro: I define the ABI. Con: on 16.7 Metal does not load plugins (measured nil,
  see Q1).

**Questions:**

- On 16.7, is there a known way to make Metal load a specific plugin (properties beyond
  `MetalPluginName`, private environment variables, `MTLDevice` overrides)?
- If Route A is unavoidable, what is the **minimal viable subset** — enough for
  `MTLCreateSystemDefaultDevice()` to return non-nil and a command queue to be created,
  without real rendering?
- Is there a third route: provide a fake **`IOGPUDevice`** so Metal takes the IOGPU path
  instead of AGX? (My `IOGPU`-named service is currently opened only by runningboardd.)

---

## Q6. Is my probe methodology sound?

A small executable, launched by a `launchd_cache_loader` shim during very early boot,
calls `MTLCreateSystemDefaultDevice()`:

- three attempts at 0 s / 20 s / 40 s, all nil;
- `access("/System/Library/Extensions/AGXMetalA11.bundle/AGXMetalA11")` succeeds in the
  same process;
- only `attempt 0` appears in the log — I suspect the process is reaped after early boot,
  but it could also be log truncation.

**Questions:**

- Is a process started from an early shim a valid place to test Metal, given that Metal
  may depend on launchd / `MTLCompilerService` being up?
- What would be a more trustworthy check — a proper LaunchDaemon, or having an existing
  SpringBoard-side process create the device?

---

## Appendix — reusable pieces I already have

- The device's HFSX root is readable block-wise over adb; the catalog is already cached
  locally for fast lookup.
- The kernel can log every selector, size, and scalar pair (`0354`–`0359` in the series).
- One boot is ~3 minutes, one kernel build ~4 minutes; budget is 300 boots, 229 used.
