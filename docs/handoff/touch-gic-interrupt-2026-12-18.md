# GT9916R GPIO interrupt path · 2026-12-18

Branch: `touch/foxlinne-interrupt`, based on `6f456cc`.

FoXLinne's `MarbleTouch.cpp` uses TLMM GPIO21 and GIC SPI INTID 240 (`32 + 208`):
the ISR clears the TLMM latch and wakes a worker that waits on an atomic IRQ
counter. The reference falls back to 1 ms polling if interrupt registration
fails. Its IRQ setup selects a falling-edge TLMM detector and a level-triggered
GIC SPI.

Patch `0384-marble-touch-gic-interrupt.patch` ports only this event-notification
path. It keeps the project's existing GENI SPI FIFO/PIO transfer, Goodix report
parser, power setup, and HID publication. It does not import FoXLinne's DMA or
SMMU-bypass transport. A missing/failed SPI registration or unexpected GIC
readback leaves GPIO21 polling enabled.

Local validation completed:

- Replayed the 15 existing patches that modify `bsd/dev/marble_touch.c`; the
  new patch applies cleanly afterward.
- Strict Clang syntax check passed against the available XNU exported headers
  with `-Wall -Wextra -Wformat=2 -Werror` (suppressing only pre-existing
  warnings in that source).
- Added the complete IRQ-route format string to the kernel marker gate.
- Full XNU build completed with `bash scripts/build_audio_hang_local.sh`.
  The build used `BUILD_WERROR=0`; this is not a warning-free, whole-kernel
  `-Werror` build. The source-level strict check above passed separately.
- The unique `CNTP_CTL_EL0` instruction was NOP-patched at `0x580388`.
  Patched kernel SHA-256:
  `1629a414b2e13e1f2668964a3dfd90008540a1cb92fe6c23ec7f2ba0d22ee1eb`.
- The matching prelink contains 13 kexts and 391,107 relocations:
  `uncatchable=0`, no missing kernel symbols, and no relocation target outside
  the blob.
- Candidate image:
  `images/touch-gpu-wifi-audio-0384-20261218.img`, 122,785,792 bytes,
  SHA-256
  `428ae2e6292a2c7ac476fd4ef0b8b27361b6d839690e22722248b6169c089f90`.
  It has ten kernel segments plus the RAMDisk; all ten kernel segments and the
  91,909,504-byte RAMDisk match the packaged inputs after payload processing.
  The 577-byte KEEPALIVE command line is below the 590-byte project budget.
- The 37-entry RAMDisk includes ADSP, WCN6855 Wi-Fi, GMU/SQE/ZAP and prelink
  inputs. It excludes `audio.bin`, `audio.plist`, `music.bin`, `ringtone.bin`,
  `metal.bin`, `metal.plist`, `metalprobe.bin`, `shim.bin` and
  `libvulkan.bin`. `marbleaudioinstall=0` also disables the audio installer.
  The candidate therefore relies on the already-installed volume copies as
  requested; those copies' on-device hashes have not been independently read.
- Read-only device preflight is recorded in
  [`verify/touch-gpu-wifi-audio-0384-20261218/preflight.json`](../../verify/touch-gpu-wifi-audio-0384-20261218/preflight.json):
  product `marble`, HFSX signature `HX`, allocation block 4096, 4,194,304
  total blocks, 380,581 free blocks, and pre-run ring counters total=355,956 /
  sequence=292. ADB reported `recovery`; `/data` was mounted, and no device
  write was made during preflight.

Not yet verified: CI replay, actual TLMM/GIC readback, IRQ polarity/trigger
behavior on iOS 16, lost-wakeup behavior under device load, touch operation,
and the combined GPU/Wi-Fi/audio behavior on-device. The image has not been
booted; treat this as an unqualified branch experiment until the one-shot test
is completed.

## Device-write boundary before the one-shot test

The image omits the duplicate Metal and audio installer payloads, but the
kernel's existing Wi-Fi setup is not fully read-only on the HFSX root:
`marble_wpa_boot_count()` writes `/usr/libexec/.marbleboot` once per boot, and
the `marblecfg=m1` default `sweetwpa=0` restores
`/usr/libexec/launchd_cache_loader` from its `.real` backup if present. These
are distinct from `fastboot boot`, which itself does not flash a partition.
No audio or Metal volume file is intended to be installed or replaced.

Because those two persistent HFS writes are part of this candidate, do not
start it until the operator has explicitly confirmed that they are acceptable.
If they are not, change the Wi-Fi persistence behavior, rebuild, repackage and
repeat the local validation before freezing a replacement criterion.
