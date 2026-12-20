# Wi-Fi UI + normalized touch fit · 0387 local build

Date: 2026-12-20. Branch: `interrupt`.

## Source and host verification

- Base is the exact 0386 linked source (0385 Wi-Fi type-0 user-client plus
  0386 framebuffer fit).
- New change is isolated in
  [`0387-marble-touch-panel-normalized.patch`](../../xnu/patches/0387-marble-touch-panel-normalized.patch).
- `git apply --check` passed against the exact local DXB XNU source.
- `python3 tools/test_touch_fit.py` passed under Clang with `-Wall -Wextra
  -Werror`; it verifies panel origin, midpoint and final-pixel normalization.
- Existing framebuffer fit and owner-fence tests still pass:
  `tools/test_fb_fit.py` and `tools/test_fb_owner_fence.py`.

## Kernel and prelink

- Raw kernel: 19,857,696 bytes, SHA-256
  `6afcb7fcf5e5b4a1e46d26505184c9a47311a3c141ff4c86717b16ccab994c33`.
- Exactly one raw CNTP_CTL instruction occurs at `0x584388`; only those four
  bytes are replaced by NOP `1f2003d5`.
- Patched kernel: 19,857,696 bytes, SHA-256
  `e94f826fc75cd4b7420d15cd953fee72feb4dcfaaeae3bffd8e6e53c69abfb0f`.
- The linked kernel contains the Wi-Fi runtime and `IO80211APIUserClient`;
  the Wi-Fi user-client, framebuffer-fit and HID-normalization markers each
  occur exactly once.
- Matching prelink: 13 kexts, 391,107 relocations, 0 uncatchable relocations,
  0 unresolved kernel symbols, 0 extra `kmod_info` entries.
- `prelink.bin`: 48,185,344 bytes, SHA-256
  `0f0134394420f5a8a935256bba976c98ff51c9b1d9cb4dc793bb36f41370378f`.
- `prelink.rel`: 6,257,744 bytes, SHA-256
  `a0207e483a6135690021338ab783af77f057983c426d1d09a97b03bb87e6a202`.
- `prelink.plist`: 2,106,587 bytes, SHA-256
  `aa1bba8eb42994df21b5a7bbc128ac75af07f862e0310acc3fe870c467b7d112`.

## Package and image

- MARBLEFW1 keeps the same 39 entries and total size as 0385; only
  `prelink.rel` differs.
- Payload: 111,247,888 bytes, 10 kernel segments plus one RAMDisk segment.
- Boot image: 122,896,384 bytes, SHA-256
  `0c9d25eafc4cabc206d825ab07c8c48f290b7268a9ee8bc4208d72e193920956`.
- `marbletime=1797741356`; boot line is 588/590 bytes.
- Static verification is
  [`static-preflight.json`](static-preflight.json).

The image has not yet been launched. The user authorized a direct one-shot
test once packaging is ready; device launch remains limited to the criteria
above.

