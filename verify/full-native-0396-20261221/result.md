# NativeMetal-ABI full image on 0396 kernel — launch result

Date: 2026-12-21 (CST).

## Diagnosis of the failed GPU boot

Previous ring (`logs/ring-full-gpu-0398-20261221.txt`,
`marbletime=1797852274`, 0398 CI kernel) showed:

- GPU hardware bring-up succeeded: GMU/HFI/CP, ZAP, accelerator published,
  `native Metal initialization result=0`, Metal payload staged.
- But the Metal ABI was the old stub: only `MARBLE ABI: sel=33 ...` scalar
  calls; no `MARBLE QUERY`, `MARBLE DEVINFO`, `MARBLE ABI: #n method=`, no
  `MARBLE NMV2 DRAW`/`MARBLE SUBMIT`; every `MARBLE GPU LIVE1` remained
  `calls=0/0 sub=0/0`.
- Cause: the 0398 CI kernel (built from numbered patches) does not contain the
  integrated Adreno740 `NativeAdrenoUserClient` / NativeMetal v2 ABI. The
  0394/0396 local kernel does (string check: `MARBLE ABI: #%u method=`,
  `MARBLE QUERY`, `MARBLE DEVINFO` present only in 0394/0396 kernels).

## Rebuild: NativeMetal only

- Image: `images/shim-full-native-0396-20261221.img`,
  139,059,200 bytes, SHA-256
  `b9429ee80dbca8b1dbb70cc3cfccd73f7e90e2c653c635c7e77d0a5f59c5646a`.
- Kernel: 0396 integrated kernel `kernel.adsp` (raw `73b9a01e…`, NOP
  `abeadc78…`) with matching 0396 prelink (391,107 relocations).
- Boot line 519/590 bytes, `marbletime=1797852842`, KEEPALIVE.
- RAMDisk 43 entries / 108,147,388 B; only NativeMetal v2 files
  (`metal.bin`, `metal.plist`, `metalprobe.bin`, `shim.bin`) added — no
  Turnip / metal2vulkan / legacy bridge payload.
- Static preflight passed (unique CNTP NOP, 10/10 segments, RAMDisk contents,
  ADT/boot-v4 wrappers, unique Metal staging/Wi-Fi/DPU/touch markers).

## Device preflight and boot

- Recovery preflight passed (`preflight-launch.json`): `marble`, geometry
  `24858624 / 470183896`, HFSX `HX`, 4096 B blocks, 4,194,304 total blocks,
  free 371,995, pre-ring `202255/178`.
- One RAM-only handoff:
  `Sending 'boot.img' (135800 KB) OKAY [3.154s]`,
  `Booting OKAY [0.108s]`, total 3.342 s.
- Device left fastboot and enumerated as `Marble iOS (USB Ethernet)`
  (VID `0x1209`, PID `0x0001`). KEEPALIVE image still running.

## Runtime verification pending

Ring was not pulled while the image is running. Next check after the user
returns the device to Recovery: the new ring must contain `MARBLE QUERY`,
`MARBLE ABI: #n method=`, `MARBLE NMV2 DRAW` and non-zero
`MARBLE GPU LIVE1 calls/sub`. No research budget counted per user instruction.

## Retrieved ring (user reported no audio)

Ring: `logs/ring-full-native-0396-20261221.txt`, identity `marbletime=1797852842`.

### GPU: now working

- `MARBLE QUERY` 17, `MARBLE DEVINFO` 16, `MARBLE ABI: #n method=` 48,
  `MARBLE NMV2` 24, `MARBLE SUBMIT` 8; `native Metal initialization result=0`.
- `MARBLE GPU LIVE1` reaches b=72: `calls=7011/7011 sub=1731/1731`.
- This confirms the NativeMetal path is actually exercising the Adreno 725
  (the previous 0398 kernel stayed at `calls=0/0`).

### Audio: intentionally disabled by boot arg, and not a proven path

- Ring line: `MarbleAudio: DMA prepare failed stage 0 (need marble-audio=2 or 3)`.
  This is expected with the 0394/0389-style `marble-audio=1` used here to keep
  the Wi-Fi SMMU route: `native_marble_audio_dma_prepare()` returns without
  setting up SMMU/ring unless `marble-audio >= 2`.
- HAL staging succeeded (`MARBLE AUDIO: HAL staged binary=0 plist=0 bytes=87408/937`),
  but nothing downstream runs with value 1.
- Prior evidence: 0388 with `marble-audio=3` reached `DMA stream=1801 IOVA=30000000
  bank=74` and `DSP audio framework ready`, but consumed CB74/slot 6 and made
  the Wi-Fi SMMU planner reject the boot's Wi-Fi route (`slot=6 reason=2 bank=74`).
  0370 IOAudio2 line sampled 17,000 reads all zero with no StartIO. No round has
  yet demonstrated audible output.
- Therefore audio is not a missing payload: enabling `marble-audio=2/3` is
  untested for audible output and conflicts with the current Wi-Fi SMMU route.
