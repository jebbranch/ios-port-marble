# NativeMetal-only full image on the 0396 integrated kernel

Date: 2026-12-21. Supersedes `../full-gpu-0398-20261221/` after the user
reported GPU still not up.

## Root cause found from the previous ring

Ring: `logs/ring-full-gpu-0398-20261221.txt`, identity `marbletime=1797852274`.
It proves GPU hardware bring-up worked (GMU/HFI/CP, ZAP, accelerator
published, `native Metal initialization result=0`, `MARBLE METAL: plugin
staged ...`), but every Metal client stopped at the wrong ABI:

- `MarbleGPU: IOAcceleratorES open by backboardd (type 16711)`
- only old scalar stub traffic: `MARBLE ABI: sel=33 scalarIn=2 ...`
- **no** `MARBLE QUERY`, `MARBLE DEVINFO`, `MARBLE ABI: #n method=`, `MARBLE
  NMV2` draws, or `MARBLE SUBMIT`;
- every `MARBLE GPU LIVE1` stayed `calls=0/0 sub=0/0` through b=92 (previous
  0394 had b=62 calls=6769 sub=1612).

The 0398 CI kernel came from the numbered `xnu/patches/` series, which lacks
the Adreno740 `NativeAdrenoUserClient` / NativeMetal v2 ABI implementation;
it only has the old `MarbleAcceleratorES` accept-all scalar stub. The 0394/0396
local kernels were built from the integrated Adreno740 source and contain the
native ABI (`MARBLE ABI: #%u method=`, `MARBLE QUERY`, `MARBLE DEVINFO`).

## Candidate: NativeMetal only

- Kernel: `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/sensor-modem-0396-20261221/image/kernel.adsp`
  (integrated 0394 source + 0396 PAS query patch; PASQ not enabled).
  Raw SHA-256 `73b9a01e43f7cb32f648a3dade8ad2c25b65a796ec686b5b2e65aa98e897bfaa`,
  CNTP-NOP SHA-256 `abeadc7823173099898b3710cad046bc4d56356909c058e13850039acbe86ac6`.
- Prelink: `.../sensor-modem-0396-20261221/image/prelink` (391,107 relocations,
  matched to this kernel; only `prelink.rel` differs from 0394).
- Image: `images/shim-full-native-0396-20261221.img`,
  139,059,200 bytes, SHA-256
  `b9429ee80dbca8b1dbb70cc3cfccd73f7e90e2c653c635c7e77d0a5f59c5646a`,
  `marbletime=1797852842`, boot line 519/590 bytes, KEEPALIVE.
- Payload: 127,414,192 bytes; RAMDisk 43 entries / 108,147,388 bytes. Adds
  only the four NativeMetal v2 payload files (`metal.bin`, `metal.plist`,
  `metalprobe.bin`, `shim.bin`); no Turnip / metal2vulkan / old bridge payload.
- Feature switches: touch M1 profile + 0384/0387 fixes, Wi-Fi (`marblewifi=3`,
  `marblewifinet=1`, `marblewifitouch=1`, `sweetwpa=1`), audio
  (`marble-audio=1`, `marbleaudioinstall=1`, ADSP), GPU/NativeMetal/DPU
  (`marblegpu=2`, `marblegpudelay=20000`, `marbleprelink=1`, `marblemetal=1`,
  `marblefb_hz=30`).

## Static preflight

`static-preflight.json` passed: unique CNTP NOP; 10/10 kernel segments;
43 RAMDisk entries (0394 base + four Metal files, only `prelink.rel` changed);
ADT map and boot-v4 wrapper match; unique markers for Wi-Fi UC0385, Metal
staging, DPU1 mode/flip and touch IRQ; NativeMetal payload bytes match the
built payload.

## Device preflight

`preflight-launch.json` passed on `2aa26095` in `recovery`: product `marble`,
geometry `24858624 / 470183896`, HFSX `HX`, 4096 B blocks, 4,194,304 blocks,
free 371,995, pre-ring `total=202255 / seq=178`. No device writes.

## Launch

User authorized this play boot (no budget counted). Exactly one RAM-only
`fastboot boot`; KEEPALIVE, no partition write. Verify the new ring for
`MARBLE QUERY`, `MARBLE ABI: #n method=`, `MARBLE NMV2 DRAW` and non-zero
`MARBLE GPU LIVE1 calls/sub` before calling the GPU path up.
