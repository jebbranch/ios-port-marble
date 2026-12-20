# Wi-Fi UI + framebuffer fit · 0386 local build

Date: 2026-12-20. Branch: `interrupt`.

## Source and host tests

- Base is the exact 0385 integrated XNU source.
- New source change is isolated in
  [`0386-marble-fb-fit-to-panel.patch`](../../xnu/patches/0386-marble-fb-fit-to-panel.patch).
- `git apply --check` passed against the exact 0388/0385 build tree.
- `python3 tools/test_fb_fit.py` passed:
  `1125x2436 logical canvas scaled to full 1080x2400 panel without edge crop`.
- `python3 tools/test_fb_owner_fence.py` passed all existing framebuffer
  owner-fence, cadence, retry and CPU-renderer checks.
- The workflow marker list now includes the complete
  `MARBLE FB FIT: logical=%ux%u panel=%ux%u mode=scale` format string.

## Kernel and prelink

- Raw kernel: 19,857,696 bytes, SHA-256
  `44a5e9a96c0c6434c93a297b6b8cdb1338c86b41b875a2c413653412d0ce920c`.
- Exactly one raw `CNTP_CTL_EL0` instruction occurs at `0x584388`; the boot
  copy replaces only those four bytes with NOP `1f2003d5`.
- CNTP-patched kernel: 19,857,696 bytes, SHA-256
  `75f2376901e83f19938a456d77d2a47712e4f91147b1275f1bfaa3545cd42e62`.
- The linked kernel contains one `IO80211APIUserClient` vtable marker, one
  `MARBLE WIFI UC0385` marker, and one `MARBLE FB FIT` marker.
- Prelink was regenerated against the iPhone X 20H392 kernelcache:
  13 kexts, 391,107 relocations, 0 uncatchable relocations, 0 kernel symbols
  without a symbol, and 0 extra `kmod_info` entries.
- `prelink.bin`: 48,185,344 bytes, SHA-256
  `0f0134394420f5a8a935256bba976c98ff51c9b1d9cb4dc793bb36f41370378f`.
- `prelink.rel`: 6,257,744 bytes, SHA-256
  `9e1a79a0a969c8af2851f9ee173427c7ea73f191e1bc5677d2fb095335281389`.
- `prelink.plist`: 2,106,587 bytes, SHA-256
  `aa1bba8eb42994df21b5a7bbc128ac75af07f862e0310acc3fe870c467b7d112`.

## Package and image

- MARBLEFW1 contains the same 39-entry inventory and total size as 0385;
  only `prelink.rel` differs from the base blob.
- Payload: 111,247,888 bytes, with 10 kernel segments and one RAMDisk segment.
- Android boot image v4: 122,896,384 bytes, SHA-256
  `7f69017b9cbe857f1ded60a8decf7d37131b836e6fcc63f13892c1a14201b5be`.
- `marbletime=1797740429`; boot line is 588/590 bytes.
- Static verification:
  [`static-preflight.json`](static-preflight.json).

The candidate is now packed and ready for the one-shot operator test. No
device operation has been performed for 0386 yet.

