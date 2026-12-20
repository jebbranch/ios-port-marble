# 0394 DPU scanout page-flip · one-shot criteria

Date: 2026-12-20. Project branch: `interrupt`.

## Candidate and scope

0394 tests the optional Marble DPU page-flip path to address black scanout
tearing. It composes frames off-scanout, then switches only validated active
pipes among three page-aligned slots inside the bootloader-reserved splash
region. It does not reset/collapse the Adreno GPU or change Wi-Fi or battery
mapping.

The path is enabled only when the framebuffer geometry, splash reservation,
active pipes, source addresses/stride, DPU latch state, and SMMU stream/context
checks pass. A rejected setup retains the existing framebuffer path. A latch
timeout freezes further slot reuse and is a failed result, not a success.

The full source is based on the 0393 snapshot plus the committed 0394 patch.
The build also applies the versioned 0384/0385 baseline patches and uses the
local Torch source overlay required by `files.arm64` (SHA-256 recorded in
`build.md`). The overlay's boot argument defaults off; the candidate does not
request Torch activation.

## Frozen artifacts

| Item | Frozen value |
|---|---|
| 0394 project patch commit | `97862e6` |
| Integrated XNU source snapshot | `34f21038473ca6cb8d0a4d87c9240a5eb9de469c` |
| Upstream base | XNU `xnu-8796.141.3`, `1b191cb58250d0705d8a51287127505aa4bc0789` |
| Image | `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0394-20261220/shim-xnu.img` |
| Image size / SHA-256 | 122,912,768 bytes / `1301e7a00cd1fbcfdcf3c5f126f0cbbfcc9a3b07eeb9a4691a7804ae2691f947` |
| Raw kernel SHA-256 | `e273d391cbae2c56cd1c60a81dd47e47043468aa89642537051331c71ac516f4` |
| CNTP-NOP kernel SHA-256 | `913406edb986586b541929be8f78acfc0528e362854b616567970421028f8d06` |
| CNTP NOP offset | `0x588388` (one raw occurrence) |
| `marbletime` | `1797768770` |
| Boot line | 588 bytes; maximum 590 |
| RAMDisk | 39 entries / 91,997,932 bytes |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |

## Static and device preflight

The exact image passed [`static-preflight.json`](static-preflight.json):
all 10 kernel segments and the RAMDisk segment match the payload, the ADT
RAMDisk map matches, the unique CNTP instruction is NOP-patched, and each
required DPU/Wi-Fi/framebuffer/battery marker occurs once in the kernel and
image. The RAMDisk has 39 entries; only `prelink.rel` differs from the 0393
baseline.

Immediately before launch, [`preflight-launch.json`](preflight-launch.json)
must pass read-only checks for serial `2aa26095`, product `marble`, userdata
geometry `24858624 / 470183896` sectors, HFSX `HX`, 4096-byte allocation
blocks, and 4,194,304 total blocks. No device writes are allowed.

## One-shot execution

The user authorized direct launch once the candidate is ready. Perform exactly
one RAM-only handoff:

```bash
SERIAL=2aa26095 bash scripts/boot_interactive.sh \
  /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0394-20261220/shim-xnu.img
```

No `flash`, `erase`, `format`, slot, GPT, `persist`, or `modemst` operation is
allowed. Do not retry this image if handoff fails or the phone hangs.

## Runtime interpretation

The matched ring is admissible only if its `MARBLE CFG1` identity equals
`marbletime=1797768770`. DPU path readiness requires
`MARBLE FB DPU1: mode=1 ready=1 reason=0` with non-zero pipe and flush masks,
and at least one `MARBLE FB DPU1: flip=...` record. Any latch-timeout record,
`ready=0`, or missing identity fails the DPU criterion; do not retry.

The operator should exercise a normal scrolling/dragging UI workload and
report whether the visible black tearing remains. A successful marker/ring
proves the DPU flip path ran; only the visual report determines whether the
tearing is resolved. Return the device to Recovery before collecting the
identity-matched ring. Wi-Fi and charging behavior are not being retested.

Launching consumes the next combined slot: Wi-Fi **96/120**, GPU **254/300**.
