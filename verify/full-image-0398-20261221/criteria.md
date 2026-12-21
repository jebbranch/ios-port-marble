# Full-feature play image (0398 kernel + 0394 packing) — 2026-12-21

User request: build the latest image containing the touch fix, Wi-Fi, audio and
GPU, then launch it once RAM-only so the user can play with it. The user
explicitly said this is a play boot and does not consume the research boot
budget, so Wi-Fi/GPU budget counters are intentionally left unchanged.

## Candidate

| Item | Value |
|---|---|
| Image | `images/shim-full-0398-20261221.img` |
| Image size / SHA-256 | 120,647,680 bytes / `b14f31ba2c392408ed8c7a7a0359686b4da3b594d79eef3affae4c831c8f6bcb` |
| Kernel | `out/fixed-profile-0398-ci524/kernel.adsp` (CNTP-NOP) |
| Raw kernel SHA-256 | `128653ea2ac569f31f0e1f40365ef99d7920a390a28ce3959d066bca8bde84e4` |
| Patched kernel SHA-256 | `bebc3aa173f2a80b63e0b18cc15e2b54260fd01950e17ac478212825e9f89c37` |
| CNTP NOP offset | `0x490388` (one raw occurrence) |
| `marbletime` | `1797852007` |
| Boot line | 386 / 590 bytes; KEEPALIVE (no `marblereboot=1`) |
| Payload | 108,999,616 bytes; 10 kernel segments + 1 RAMDisk |
| RAMDisk | 91,997,916 bytes; 39 entries; only `prelink.rel` differs from 0394 |
| Prelink | `prelink.bin` 48,185,344 B; `prelink.rel` 6,257,728 B; `prelink.plist` 2,106,587 B; 13 kexts / 391,106 relocations |

The kernel is the newest admitted iOS-target build (#524, commit `c8f98cb`,
patches 0001–0398). Commits after it (0399–0401) are pure unused modem codec
sources and do not change any touch/Wi-Fi/audio/GPU/display code. The IMG
packing mirrors the tested 0394 full-feature KEEPALIVE recipe, with the 14
fixed keys supplied by the 0398 compile-time profile.

## Full boot line

```text
debug=0xc keepsyms=1 -noprogress marbleusb=2 marblesample=- cs_enforcement_disable=1 unentitled_ios_sim_launch=1 marbleiolog=- marbleadsp=1 marblecfg=m1 marbleglink=1 marblei2c=1 sweetwpa=1 marblebufs=30 marbleprelink=1 marblegpu=2 marblegpudelay=20000 marblemetal=1 marblefb_hz=30 marble-audio=1 marblewifi=3 marblewifinet=1 marblewifitouch=1 marbleadspdelay=3000 marbletime=1797852007
```

Feature switches: `marblecfg=m1` (touch defaults + `marble_touch=1`),
`marblewifi=3` + `marblewifinet=1` + `marblewifitouch=1` + `sweetwpa=1`
(Wi-Fi firmware/runtime/UI path), `marble-audio=1` + `marbleadsp=1` +
fixed `marbleaudioinstall=1` (ADSP + audio HAL install), `marblegpu=2` +
`marbleprelink=1` + `marblemetal=1` (NativeMetal/DPU path).

## Payload boundary

- RAMDisk carries ADSP split firmware, WCN6855 firmware, GMU/SQE/ZAP
  microcode, the 0398-matched prelink, and `audio.bin`/`audio.plist`.
- `METAL_PAYLOAD=0`: the NativeMetal bundle is already installed on the
  device's HFSX volume from the previous 0394 boot; omitting the duplicate
  installer matches the 0394-tested packaging.
- Expected persistent HFSX writes during boot: `marbleaudioinstall=1`
  stages the updated audio HAL/plist; `sweetwpa=1` may stage the Wi-Fi
  daemon/job and preserve `launchd_cache_loader.real`; the Wi-Fi boot counter
  updates `/usr/libexec/.marbleboot`. No partition flash/erase/format is used.

## Static preflight

`static-preflight.json` (produced by the local copy `verify_full_image.py`,
which accepts the 0398 16-byte-shorter `prelink.rel`) passed:

- unique CNTP NOP; 10/10 kernel segments match;
- RAMDisk 39 entries, same inventory as 0394, only `prelink.rel` changed;
- ADT RAMDisk mapping, shim Image, boot-v4 wrapper all match;
- unique markers in kernel and image: `MARBLE WIFI UC0385` (1),
  `MARBLE FB DPU1: mode=...` (1), `MARBLE FB DPU1: flip=...` (1),
  `MARBLE FIXED1` (1), plus touch (`MARBLE TOUCH: event loop gpio21 interrupt`)
  and GPU/Metal (`MARBLE GPU LIVE1`) present as compiled paths.

## Read-only device preflight

`preflight-launch.json` passed on serial `2aa26095` (Android `device`, root):
product `marble`, partition geometry `24858624 / 470183896`, HFSX `HX`,
4096-byte blocks, 4,194,304 total blocks, 368,274 free blocks,
pre-ring `total=1112357 / seq=3907`. No device writes were made by preflight.

## One-shot play launch

Explicitly authorized by the user in this session ("帮我启动之后我拿来玩");
this is a play boot and is not counted against the Wi-Fi/GPU research budget.

```bash
SERIAL=2aa26095 bash scripts/boot_interactive.sh images/shim-full-0398-20261221.img
```

Handoff is exactly one RAM-only `fastboot boot` (plus `adb reboot bootloader`
from Android). No `flash`, `erase`, `format`, slot, GPT, `persist` or `modemst`
operation is allowed. Do not retry if handoff fails or the phone hangs.

## Runtime expectations and known limits

- Success of handoff: fastboot Sending/Booting `OKAY`; device leaves fastboot
  and boots into iOS (SpringBoard / Settings).
- This is an interactive KEEPALIVE image; it stays in iOS until the user
  reboots (hold Power until screen goes dark, then boot TWRP/Recovery).
- Known experimental limits from prior rounds still apply: Wi-Fi association /
  DHCP / ARP worked on 0389 but the status-bar icon contract (`caps=0`) was
  still incomplete; audio has not been proven to produce audible output;
  GPU/Metal/DPU runs but black-gap/frame-cadence issues were reported on 0394.
  If the device panics or hangs, hold Power to return to Recovery.
