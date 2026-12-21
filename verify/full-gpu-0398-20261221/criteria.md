# Full-feature GPU-inclusive image (0398 kernel + 0394 packing + NativeMetal payload)

Date: 2026-12-21. Follow-up to `../full-image-0398-20261221/` after the user
noted the first image did not carry the GPU payload.

## What changed

The first full-feature image used `METAL_PAYLOAD=0`, so its RAMDisk omitted
`metal.bin` / `metal.plist` / `metalprobe.bin` / `shim.bin` and relied on the
volume copy. The user pointed out that this image had no GPU payload. This
candidate sets `METAL_PAYLOAD=1` and packs the four verified NativeMetal
payload files (A725-8796-v1) into the RAMDisk, so the image is self-contained:

- RAMDisk entry count: 39 -> 43 (adds `metal.bin`, `metal.plist`,
  `metalprobe.bin`, `shim.bin`); all other entries match the 0394 reference
  except the 0398-matched `prelink.rel`.
- `MARBLE METAL: plugin staged ...` marker is unique in kernel and image.
- No other boot/profiling/budget change versus the first play image.

## Candidate

| Item | Value |
|---|---|
| Image | `images/shim-full-gpu-0398-20261221.img` |
| Image size / SHA-256 | 136,794,112 bytes / `eb3d16e1610adb1c2c8e28484c2f7cb032512f3fbd59ba4437292d26288199f0` |
| Kernel | `out/fixed-profile-0398-ci524/kernel.adsp` |
| Raw / patched SHA-256 | `128653ea…b8de84e4` / `bebc3aa1…89c37` |
| `marbletime` | `1797852274` |
| Boot line | 386 / 590 bytes, KEEPALIVE |
| Payload | 125,149,072 bytes; 10 kernel segments + 1 RAMDisk |
| RAMDisk | 108,147,372 bytes, 43 entries |
| Metal payload | `metal.bin` 15,990,976 B; `metal.plist` 813 B; `metalprobe.bin` 88,320 B; `shim.bin` 69,184 B |

## Static preflight

`static-preflight.json` passed: CNTP NOP unique; 10/10 kernel segments match;
all four Metal payload entries match `out/nativemetal/payload` byte-for-byte;
RAMDisk magic MARBLEFW1; ADT map and boot-v4 wrapper match; unique markers for
Wi-Fi UC0385, Metal plugin staging, DPU1 mode/flip, and FIXED1.

## Device preflight

`preflight-launch.json` passed on serial `2aa26095` in `recovery`: product
`marble`, geometry `24858624 / 470183896`, HFSX `HX`, 4096 B blocks,
4,194,304 total blocks, free 372,517, pre-ring `total=186379 / seq=140`.
No device writes during preflight.

## Launch

User authorized this play boot (and explicitly said no budget is consumed).
One RAM-only `fastboot boot` via `scripts/boot_interactive.sh`; no flash,
erase, format, slot, GPT, persist or modemst write. KEEPALIVE image stays in
iOS until manual reboot.
