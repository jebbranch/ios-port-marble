# 0393 local build record

Date: 2026-12-20. Branch: `interrupt`.

## Source and host validation

- `0393-marble-batt-update-timing.patch` was applied to the already-integrated
  0392 XNU source. It only adds monotonic timing around the existing battery
  poll and `IOPMPowerSource::updateStatus()` call.
- `python3 tools/test_battery_timing.py --source
  /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0390b-20261220/dxb/xnu`
  passed with `-Wall -Wextra -Wformat=2 -Werror`.
- Existing host regressions passed:
  `tools/test_fb_fit.py`, `tools/test_fb_owner_fence.py`, and
  `tools/test_touch_fit.py`.
- The Wi-Fi bundle is unchanged from 0392; its object SHA-256 remains
  `2653b90da8bf22b57ff7f6eb85ee3e5a591a7770ff32588ef249288f15fedb31`.

## Kernel and prelink

- Incremental XNU build used the validated integrated DXB tree. Patch replay was
  skipped (`CODEQL=1`) because the tree already contained the complete 0392
  source and staged dependencies; 0393 was applied before rebuilding.
- Raw linked kernel: 19,890,464 bytes,
  SHA-256 `fbb685ca173a42ba3a0fff8b00f6a5afebf0a41dca1b192ed070033635880964`.
- The raw kernel contains exactly one CNTP control instruction and unique 0392
  battery-map / 0393 battery-timing markers; Wi-Fi runtime symbols are present.
- CNTP-NOP kernel: 19,890,464 bytes,
  SHA-256 `62f68b5a5ec5187c66e885a571617f1579857d49274d1ced6004277659ee6c56`,
  unique instruction at `0x588388`.
- Prelink: 13 kexts / 391,107 relocations; zero uncatchable relocations, zero
  missing kernel symbols, and zero extra `kmod_info` entries.
- `prelink.bin`: 48,185,344 bytes, SHA-256
  `0f0134394420f5a8a935256bba976c98ff51c9b1d9cb4dc793bb36f41370378f`.
- `prelink.rel`: 6,257,744 bytes, SHA-256
  `ebf5522694828743eb3367323391f20428fac5e77023582956394ad46b9c279f`.
- `prelink.plist`: 2,106,587 bytes, SHA-256
  `aa1bba8eb42994df21b5a7bbc128ac75af07f862e0310acc3fe870c467b7d112`.

## Package

`scripts/mkimage.sh` used the 0392 KEEPALIVE profile and same 39-entry RAMDisk
assets, with `METAL_PAYLOAD=0` to match the already-tested baseline. The final
image is 122,912,768 bytes, SHA-256
`ebea3352289f34d044b47569c09c89a21899327c5aaa725412e2b2190c17a5b0`;
`marbletime=1797753997`, boot line 588 bytes. Exact artifact verification is
in [`static-preflight.json`](static-preflight.json).

At the time this build record was written, no CI run, push, device write, or
device boot had occurred. The later single authorized RAM-only boot and its
matching-ring result are documented in [`result.md`](result.md); no flash or
partition write occurred.
