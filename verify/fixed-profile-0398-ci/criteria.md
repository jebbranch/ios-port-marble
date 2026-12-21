# 0398 compile-time profile image criteria

This is a profile-witness boot candidate, not a PASQ, Wi-Fi, audio, GPU, sensor
or modem-firmware experiment. Commit this criterion before generating/using the
image; do not edit it after a boot.

## Frozen cmdline semantics

Keep the existing `mkimage.sh` boot configuration and require:

- `marblecfg=m1`
- `marbleadsp=0` (do not initialize firmware/PAS)
- `marbleprelink=1`
- `marblefb_hz=30`, `marblebufs=30`
- M1 defaults resolve `marbleglink=0`, `marblei2c=0`
- `KEEPALIVE=1`: no `marblereboot=1`
- no `marblepasq=1`; the single PAS query was already used by 0396
- no runtime Wi-Fi, GPU, Metal, audio or Torch activation selectors
- compile-time installer flag `marbleaudioinstall=1` remains enabled, but this
  image carries no `audio.bin`, `audio.plist` or music asset, and selects no
  audio playback
- generated `marbletime=<10 decimal digits>` is unique

`cpus=8` and the other 13 values in `MARBLE FIXED1` must resolve from the
kernel compile-time profile, not the cmdline. Final line must be at most 590
bytes. A host preview using the current base is 197 bytes before the generated
`marbletime` token; the actual packaged line is the checker report's authority.

## Offline pass gates

- CI release identity is this exact run/commit, target `ios`, and
  `patch_gate: passed`; verify release SHA against `SHA256SUMS`.
- Raw and CNTP-patched kernel bytes differ only at the unique CNTP
  `0x28e21bd5` instruction, changed to NOP `0x1f2003d5`.
- The exact fixed-profile witness is unique in raw kernel, patched kernel and
  final boot image. All 14 fixed keys are absent from the payload cmdline.
- Every kernel Mach-O segment in the payload exactly matches the patched
  kernel; one RAMDisk segment exactly matches the supplied firmware blob, and
  ADT mapping equals the payload RAMDisk range.
- The RAMDisk contains only the expected ADSP split images plus the three
  prelink files. Prelink is generated against this exact kernel and reports
  zero uncatchable, missing, outside-region, or extra-kmod relocations.
- Android boot header is v4; shim Image and initramfs bodies exactly match the
  packaged parts; no bytes trail the signed image.
- Candidate remains offline-validated only. Before any device handoff, perform
  the current Recovery/HFSX/ring/identity preflight and use only RAM-only
  `fastboot boot`; never flash or write a partition.

## Current candidate line preview

The exact fixed/non-fixed tokens are frozen by the points above. Current
pre-build preview (197 bytes, before generated time):

```text
debug=0xc keepsyms=1 -noprogress marbleusb=2 marblesample=- cs_enforcement_disable=1 unentitled_ios_sim_launch=1 marbleiolog=- marbleadsp=0 marblecfg=m1 marbleprelink=1 marblefb_hz=30 marblebufs=30
```

