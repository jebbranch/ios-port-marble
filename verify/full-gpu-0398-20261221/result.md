# Full-feature GPU-inclusive image — launch result

Date: 2026-12-21 (CST).

## Why this rebuild

The first play image (`images/shim-full-0398-20261221.img`) set
`METAL_PAYLOAD=0`, so its RAMDisk carried GPU firmware and prelink but not the
NativeMetal userland payload (`metal.bin`, `metal.plist`, `metalprobe.bin`,
`shim.bin`); it relied on the previously installed volume copy. The user
reported that the image had no GPU payload and rebooted the device.

## Rebuild

`METAL_PAYLOAD=1` with the four verified files in
`out/nativemetal/payload` (A725-8796-v1). Image:
`images/shim-full-gpu-0398-20261221.img`, 136,794,112 B,
SHA-256 `eb3d16e1610adb1c2c8e28484c2f7cb032512f3fbd59ba4437292d26288199f0`,
`marbletime=1797852274`, KEEPALIVE, 386-byte boot line. RAMDisk 43 entries /
108,147,372 B; payload 125,149,072 B.

Static preflight passed (`static-preflight.json`): unique Metal staging
marker `MARBLE METAL: plugin staged binary=%d plist=%d probe=%d shim=%d
bytes=%u/%u/%u/%u`, all four payload files match source hashes, 10/10 kernel
segments match, RAMDisk/adapter/boot-v4 wrapper match.

## Device preflight and handoff

- Preflight (`preflight-launch.json`) on `2aa26095` in `recovery`: product
  `marble`, HFSX `HX`, 4096 B blocks, 4,194,304 total blocks, free 372,517,
  pre-ring `total=186379 / seq=140`. No device writes.
- One RAM-only handoff:
  `Sending 'boot.img' (133588 KB) OKAY [3.119s]`, `Booting OKAY [0.106s]`,
  total 3.306 s. No flash/erase/format or partition write.
- Within ~10 s adb/fastboot dropped the device and macOS enumerated
  `Marble iOS (USB Ethernet)` (VID `0x1209`, PID `0x0001`, Manufacturer
  `ios-marble`, version 1.00, 480 Mb/s). The KEEPALIVE image remains in iOS.

## Budget note

Per the user's explicit instruction this is a play boot that consumes no
Wi-Fi/GPU research budget; counters were left unchanged. The ring was not
pulled while the image is running.
