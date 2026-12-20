# 0390 local build record

Date: 2026-12-20. Branch: `interrupt`.

## Source and host checks

- New repository commit `5e7d83d` adds the staged framebuffer and PMIC battery
  patches; `eae81c6` aligns `scripts/marble_profile.py` with the new m1 literal.
- `git apply --check` passed for the combined patch against a clean
  XNU 8796.141.3 checkout.
- `python3 tools/test_fb_fit.py`: PASS.
- `python3 tools/test_fb_owner_fence.py`: PASS.
- `python3 tools/test_touch_fit.py`: PASS.
- DXB pin `663906528d1cd5ea8fde7de6f16de73db9511549`.
- Wi-Fi compiler: Clang 19.1.7 from
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/trees/toolchain-llvm19/bin`.
- XNU build: Xcode Apple Clang, macOS SDK 14.0, KDK 13.5 (22G74).
- Wi-Fi archive: 111 objects, zero missing imports, duplicate definitions or
  XNU collisions.

## Kernel, prelink and package

- Linked raw kernel: 19,857,696 bytes,
  SHA-256 `e874d8bac9a01a3649a80ee51b5345581f8ee8c7211c4b3b828f376334936998`.
- CNTP-patched kernel: 19,857,696 bytes,
  SHA-256 `721058c73cb09d5093b63eec275461d071136d1e3b04d6c1dad6cdd7d476a934`.
- Prelink: 13 kexts, 391,107 relocations, zero uncatchable relocations,
  zero missing kernel symbols and zero extra `kmod_info` entries.
- `prelink.bin`: 48,185,344 bytes, SHA-256
  `0f0134394420f5a8a935256bba976c98ff51c9b1d9cb4dc793bb36f41370378f`.
- `prelink.rel`: 6,257,744 bytes, SHA-256
  `d4fd438f5951848c84d79b8f5c1411abda49cc7ef2cc8c5866e8ba8104fa0452`.
- `prelink.plist`: 2,106,587 bytes, SHA-256
  `aa1bba8eb42994df21b5a7bbc128ac75af07f862e0310acc3fe870c467b7d112`.
- Android boot image v4: 122,896,384 bytes,
  SHA-256 `bed3c3870e1465c053cc0907119c6e59262a57d7ad3c29d7cf43a839e3965349`.
- Static report: [`static-preflight.json`](static-preflight.json).

The complete external build tree is under
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0390b-20261220/`.
It contains the exact kernel, MARBLEFW1 blob, prelink, shim and image used for
the one-shot handoff.
