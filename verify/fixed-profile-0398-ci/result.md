# 0398 compile-time profile image: offline result

## CI provenance

- CI run #524: `50734810781`, completed success.
- Workflow commit:
  `c8f98cb440cf8aa691c757b9c7b7ee38999b2980`.
- Target/release: iOS ABI / `kernel-profile`; patch and marker gate passed.
- Raw release kernel: 17,609,432 B,
  SHA-256 `128653ea2ac569f31f0e1f40365ef99d7920a390a28ce3959d066bca8bde84e4`.
- CNTP: exactly one raw instruction, offset `0x490388`; patched to NOP.
- Patched kernel SHA-256:
  `bebc3aa173f2a80b63e0b18cc15e2b54260fd01950e17ac478212825e9f89c37`.
- Rebuilt Route-A prelink for this kernel: 13 kexts, 391,106 relocations;
  uncatchable 0, missing 0, outside-region 0, extra `kmod_info` 0.

## Image and static validation

- Local image:
  `out/fixed-profile-0398-ci524/shim-xnu.img`, 107,896,832 B,
  SHA-256 `256c095482ad70d1e053a1764571d2301f295c77241642fa9ae6066fc885b726`.
- `static-preflight-0398-ci524.json`: passed, profile-only mode.
- Fixed-profile marker occurs exactly once in kernel and final image.
- All 14 compile-time keys are absent from cmdline. The actual line is
  219/590 B and carries `marbletime=1797831720`.
- All 10 XNU payload segments exactly match the CNTP-patched kernel. One
  79,247,855 B RAMDisk segment exactly matches the firmware blob and is mapped
  by the payload ADT at `0x84257c000` (padded size `0x4b94000`).
- RAMDisk has 30 entries: ADSP split firmware plus the three rebuilt prelink
  assets only. No Wi-Fi, GPU, Metal, audio-HAL, music, or Torch asset is packed.
- Android boot-v4 wrapper, shim Image, initramfs and final length all match.
- `marblecfg=m1`, `marbleadsp=0`, `marbleprelink=1`,
  `marblefb_hz=30`, `marblebufs=30`; KEEPALIVE removes `marblereboot=1`.
  `marblepasq=1` is absent: this candidate does not repeat the one-shot query.

No device access or boot has occurred for this candidate. It has not been
accepted as booted or runtime-validated. The next action is a fresh
Recovery/HFSX/ring preflight and one user-authorized RAM-only `fastboot boot`.
