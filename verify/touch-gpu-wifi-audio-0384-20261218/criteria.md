# Touch IRQ + GPU + Wi-Fi + audio · 2026-12-18

## Frozen candidate and scope

One interactive, RAM-only boot of the image below, then hand the device to the
operator for a short combined test. This tests the FoXLinne-derived GPIO21/GIC
event path together with the requested GPU/Metal, Wi-Fi and short-sound
configuration. It does not test baseband, flash firmware, or authorize any
`flash`, `erase`, `format`, `set_active`, `oem`, GPT, `persist` or `modemst`
operation.

| Item | Frozen value |
|---|---|
| Branch / source commit | `touch/foxlinne-interrupt` / `1229a0b` |
| Image | `images/touch-gpu-wifi-audio-0384-20261218.img` |
| Image size / SHA-256 | 122,785,792 bytes / `428ae2e6292a2c7ac476fd4ef0b8b27361b6d839690e22722248b6169c089f90` |
| Patched kernel SHA-256 | `1629a414b2e13e1f2668964a3dfd90008540a1cb92fe6c23ec7f2ba0d22ee1eb` |
| `marbletime` | `1797592782` |
| Boot line | 577 bytes; maximum 590 bytes |
| Mode | KEEPALIVE, eight CPUs, no `marblereboot=1` |
| RAMDisk | 37 entries, 91,909,504 bytes |
| Prelink | 13 kexts; 391,107 relocations; zero uncatchable relocations |
| Device | serial `2aa26095`, expected product `marble` |
| Recorded budgets before this test | Wi-Fi 83/120; GPU 241/300; one boot at most |

## Exact feature configuration

The literal command line is recorded in `out/touch-gpu-wifi-audio-0384-20261218/image.log`
and embedded in the frozen image. Relevant settings:

```text
marblecfg=m1
marblebufs=30
marbleprelink=1
marblegpu=2 marblegpudelay=2000 marblemetal=1 marblefb_hz=30
marble-audio=3 marbleaudioinstall=0
marblewifi=3 marblewififw=3 marblewifimhi=30 marblewifidrv=4
marblewifinet=1 marblewifireside=3600 marblewifitouch=1
```

`marblecfg=m1` supplies `marbletouch=0`, `marble_touch=1`,
`marblefb_noconsole=1`, `marblebatt=0`, `marbleglink=0`, `marblei2c=0`,
`ufslogsecs=1` and `sweetwpa=0`. There is deliberately no
`marblereboot=1`; this is an interactive KEEPALIVE run.

## Payload and volume boundary

- The user requested omitting duplicate startup payloads because Metal and
  audio contents are already on the volume. The RAMDisk therefore excludes
  `audio.bin`, `audio.plist`, `music.bin`, `ringtone.bin`, `metal.bin`,
  `metal.plist`, `metalprobe.bin`, `shim.bin` and `libvulkan.bin`.
- ADSP, WCN6855 firmware, GMU/SQE/ZAP firmware and the matching prelink remain
  in RAMDisk. The audio install is explicitly disabled with
  `marbleaudioinstall=0`. The existing volume copies are relied on per the
  user's statement; their current device hashes were not independently read.
- **Known persistent HFSX writes:** the compiled Wi-Fi boot counter increments
  `/usr/libexec/.marbleboot`. With the `m1` default `sweetwpa=0`, the existing
  code restores `/usr/libexec/launchd_cache_loader` from
  `/usr/libexec/launchd_cache_loader.real` if that backup exists. These writes
  are separate from the RAM-only `fastboot boot` operation.
- The device preflight was read-only and passed. Its snapshot is in
  `preflight.json`: ADB state `recovery`, product `marble`, HFSX `HX`,
  4096-byte allocation blocks, 4,194,304 total blocks, 380,581 free blocks,
  pre-ring total 355,956 / sequence 292. `/data` was mounted during preflight.
- Do not execute the boot until the operator has explicitly approved those
  two HFSX writes. If not approved, stop and prepare a no-write Wi-Fi variant;
  it requires a source change, complete rebuild, fresh image and new frozen
  criteria.

## Local validation already completed

- Full XNU build completed; unique `CNTP_CTL_EL0` at kernel offset `0x580388`
  is NOP-patched. The build used `BUILD_WERROR=0`; the whole kernel was not a
  strict `-Werror` build. Strict touch-source stub syntax validation passed
  separately, suppressing only warnings already present in that source.
- The candidate is Android boot image v4. The 577-byte command line is under
  budget, has the required feature flags, and has no automatic reset flag.
- The ten kernel segments match the patched kernel after payload fixup handling;
  the eleventh segment matches the 91,909,504-byte RAMDisk. CNTP instruction
  count in the raw kernel is exactly one; patched bytes at `0x580388` are NOP.
- RAMDisk entry count is 37 and the excluded audio/Metal filenames above are
  absent. IRQ route and event-loop marker strings are each present exactly once
  in the candidate kernel/image.
- CI replay was not run. Actual GPIO/GIC values, IRQ delivery, touch behavior,
  GPU/Metal rendering, Wi-Fi runtime, audio plugin load and sound remain
  unverified until a permitted device test.

## One-shot execution and decision rules

After the write boundary is approved, redo the preflight immediately before
launch. Require the expected serial/product, HFSX `HX`, valid geometry, a fresh
pre-ring and unchanged candidate SHA. Then run only one `fastboot boot` of the
frozen image. Do not automatically retry or send any other fastboot command
that writes storage.

The combined test is accepted only as separate evidence, not as a single
all-or-nothing claim:

1. **Touch IRQ:** ring shows `MARBLE MARBLE TOUCH: IRQ route=240
   gic=level tlmm=falling status=0` and the readback satisfies `(readback & 7)
   == 3`; the event loop reports `interrupt=1`; the operator confirms taps and
   swipes work. A polling fallback may preserve touch but is not an IRQ pass.
2. **GPU/Metal:** iOS remains responsive while rendering normal UI; record any
   GPU/Metal initialization failure, corruption, stall or crash separately.
   Do not actively collapse GPU.
3. **Wi-Fi:** record the embedded runtime's actual milestones and any scan or
   connection observed. A marker alone is not proof of internet connectivity.
4. **Audio:** only a brief sound at system volume no higher than 1/16; do not
   play a long tone. `marblebufs=30` is required. Plugin load, PCM evidence and
   audible sound are separate outcomes.

If the device hard-hangs, heats unusually, develops persistent visual
corruption, or stops responding, stop the interaction. For a hard hang, only
advise the operator to hold the power button; do not auto-reboot or retry. When
the operator returns it to Recovery, collect the ring read-only and accept it
only if its `marbletime` is exactly `1797592782` and counters advanced from the
preflight snapshot. The KEEPALIVE image has no automatic reset.
