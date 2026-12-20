# 0394 local build record

Date: 2026-12-20. Branch: `interrupt`.

## Source and host validation

- Project patch `0394-marble-dpu-scanout-flip.patch` is committed as
  `97862e6`; it is based on the 0393 source snapshot and passed
  `git apply --check -p1` on a clean 0393 full-XNU worktree.
- The full source used for the fresh local build was reconstructed from XNU
  tag `1b191cb58250d0705d8a51287127505aa4bc0789` with
  `marble-unified-0394.patch` (SHA-256
  `84d4de6907e677ef67869c48fca442452a5f29b849965dbadec08ab08cd317c8`),
  followed by the versioned 0384 and 0385 patches. The resulting DPU, battery,
  HID, and Wi-Fi source files match the isolated 0394 snapshot.
- The primary `trees/dev/dxb/xnu` was not changed. Its existing uncommitted
  touch and Wi-Fi source changes were left intact. The build's local-only
  `bsd/dev/marble_torch.c` overlay is byte-identical to the still-preserved
  primary-tree file (SHA-256
  `79203550b99f221769f0f40e8f3f67fc1c33957103e4b5080de73993ea1b6225`).
  The overlay was required because the integrated `files.arm64` references it;
  `marbletorch` was not enabled in the boot line.
- Host regressions passed:
  `tools/test_fb_fit.py`, `tools/test_fb_owner_fence.py`, and
  `tools/test_fb_dpu_scanout.py` (with ASan/UBSan and strict warnings).
- Wi-Fi bundle: 111 wireless objects, 0 missing imports, 0 duplicate
  definitions, 0 XNU collisions. Bundle object SHA-256:
  `2653b90da8bf22b57ff7f6eb85ee3e5a591a7770ff32588ef249288f15fedb31`.
- XNU build: DXB `663906528d1cd5ea8fde7de6f16de73db9511549`, Xcode Apple Clang,
  macOS SDK 14.0, KDK 13.5 (22G74); Wi-Fi archive Clang 19.1.7. The final
  resumed `make install` returned 0 and logged `XNU Build Done!` in
  [`unified-kernel-build.log`](</Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0394-20261220/unified-kernel-build.log>).
  The initial numbered-patch attempt is recorded in
  [`build.log`](</Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0394-20261220/build.log>)
  (fresh DXB dependency fetch returned status 35). The unified build log records
  an initial compile blocked by the missing local Torch source; the exact
  source was copied from the primary tree and the resumed build completed
  without modifying it.

## Kernel and prelink

- Raw linked kernel: 19,874,456 bytes,
  SHA-256 `e273d391cbae2c56cd1c60a81dd47e47043468aa89642537051331c71ac516f4`.
- Required `_marble_wifi_runtime_start`, `_nw_wifi_start`,
  `_marble_wifi_smmu_commit`, and `_marble_torch_start` symbols are present.
- The raw kernel contains one CNTP control instruction; patched kernel:
  19,874,456 bytes, SHA-256
  `913406edb986586b541929be8f78acfc0528e362854b616567970421028f8d06`,
  NOP at `0x588388`.
- DPU setup, timeout, flip, framebuffer fit/stage, Wi-Fi UI, Torch, and battery
  timing markers each occur exactly once in the kernel.
- Prelink: 13 kexts / 391,107 relocations; 0 uncatchable relocations,
  0 missing kernel symbols, 0 extra `kmod_info` entries.
- `prelink.bin`: 48,185,344 bytes, SHA-256
  `0f0134394420f5a8a935256bba976c98ff51c9b1d9cb4dc793bb36f41370378f`.
- `prelink.rel`: 6,257,744 bytes, SHA-256
  `46bd0ee0fe96e553c77a7c9290c4f5a53df8e35a6e229c972b75b3ed8d9a534a`.
- `prelink.plist`: 2,106,587 bytes, SHA-256
  `aa1bba8eb42994df21b5a7bbc128ac75af07f862e0310acc3fe870c467b7d112`.

## Package

The 0393 KEEPALIVE profile was reused with `METAL_PAYLOAD=0`; GPU/Wi-Fi
firmware, the audio payload, and prelink were included as before. The final
image is 122,912,768 bytes, SHA-256
`1301e7a00cd1fbcfdcf3c5f126f0cbbfcc9a3b07eeb9a4691a7804ae2691f947`,
`marbletime=1797768770`, boot line 588 bytes. Exact image validation is in
[`static-preflight.json`](static-preflight.json).

No CI run, push, device write, or device boot has occurred for 0394 yet.
