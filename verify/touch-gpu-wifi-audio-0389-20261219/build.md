# 0389 Wi-Fi / MarbleAudio isolation build

Date: 2026-12-19. Branch: `interrupt`.

## Inputs and scope

- This is a repackaging of the exact 0388 linked kernel and RAMDisk; no XNU or
  Wi-Fi source, object, bundle, firmware, or prelink was rebuilt or changed.
- Patched kernel: `kernel.adsp`, 19,854,272 bytes, SHA-256
  `3c134ac5bf49b6ff567cc055e0c338bb31518fc8f4d2c54fe193b4fd8f5eb6c0`.
- RAMDisk: 39 entries / 91,997,932 bytes, SHA-256
  `f139566c8d27500d2d26148d27a62fb4694494ccd514b9709c7c0119d165ff66`.
- Base ADT SHA-256:
  `53fe760b4f6fcd2434c6899370997e33f5ff81325b0e46ca3d0cfe46cf492181`.
- The integrated source patch used to build 0388 is
  `out/wifi-repair-0387/marble-unified-20261219.complete.patch`, SHA-256
  `024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3`.
  Its `native_marble_audio_dma_prepare()` returns without SMMU programming for
  `marble-audio < 2`; its caller also skips legacy APM/amp/tone for any
  nonzero `marble-audio`.

## Repack

The 0389 command line is exactly the 0388 line apart from
`marble-audio=3` → `marble-audio=1` and the new identity. It was packed with
the existing `scripts/mkpayload.py`, then wrapped by `shim/build_xnu.sh` in an
isolated output directory. The complete 122,892,288-byte Android boot image is
kept at the `shim/shim-xnu.img` path in the criteria. A second duplicate copy
was not retained because the external volume was full; the failed partial
copy was removed.

## Static validation

- Image is an Android boot image; its kernel body exactly matches the built
  shim `Image`, and the shim image ends with the exact rebuilt payload.
- All 10 linked-kernel payload segments match the 0388 patched kernel.
- The 11th segment matches the exact 0388 RAMDisk bytes; ADT RAMDisk physical
  address/size matches that segment.
- Boot line is 588 bytes, within the 590-byte budget; `marble-audio=1` and
  `marbletime=1797690084` each occur once, `marble-audio=3` and
  `marblereboot=1` are absent.
- CNTP_CTL raw instruction count is zero; the Wi-Fi SMMU conflict diagnostic
  marker occurs once in the unchanged kernel.
- The only semantic boot-argument change against 0388 is the audio mode;
  the identity is refreshed as required.

This is a local packaging/static result. The immediate device preflight and
one-shot launch are recorded in [`result.md`](result.md). The Wi-Fi code and
previously passing 0388 host-test inputs are unchanged.
