# Wi-Fi UI + framebuffer fit · 0386 one-shot criteria

Date: 2026-12-20. Branch: `interrupt`.

## Candidate and scope

0385 proved that type-0 `IO80211APIUserClient` creation is accepted, but the
status icon remained hollow because the selector ABI is still unsupported and
`en0 caps=0` remains unchanged. The 0385 ring also proved the display geometry
problem: userland renders an iPhone X logical canvas of 1125x2436 (375x812
points at display scale 3), while the physical panel is 1080x2400 and the
framebuffer copied the canvas without scaling.

0386 changes only the display path:

- retain the 1125x2436 logical display contract used by UIKit;
- scale each submitted surface rectangle to the full 1080x2400 panel instead
  of center-cropping it;
- apply the inverse transform to touch coordinates;
- emit one bounded `MARBLE FB FIT` witness.

The Wi-Fi user-client, capabilities, radio path, audio, GPU ownership and
prelink closure are otherwise unchanged from 0385.

| Item | Frozen value |
|---|---|
| Integrated baseline | 0385 source plus `xnu/patches/0386-marble-fb-fit-to-panel.patch` |
| Candidate image | `out/wifi-ui-0386-20261220/shim-xnu.img` |
| Image size / SHA-256 | 122,896,384 bytes / `7f69017b9cbe857f1ded60a8decf7d37131b836e6fcc63f13892c1a14201b5be` |
| Raw kernel SHA-256 | `44a5e9a96c0c6434c93a297b6b8cdb1338c86b41b875a2c413653412d0ce920c` |
| CNTP-patched kernel SHA-256 | `75f2376901e83f19938a456d77d2a47712e4f91147b1275f1bfaa3545cd42e62` |
| CNTP NOP offset | `0x584388`, exactly one raw `msr CNTP_CTL_EL0, x8` |
| `marbletime` | `1797740429` |
| Boot line | 588 bytes; maximum 590 |
| RAMDisk | 39 entries / 91,997,932 bytes |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |
| Budget after one launch | Wi-Fi 91/120; GPU 249/300 |

The boot line is identical to 0385 except for `marbletime`; no new boot
argument is needed because fit mode is selected automatically whenever the
presented logical canvas differs from the physical panel.

## Device boundary

- Exactly one RAM-only `fastboot boot` is in scope, for serial `2aa26095`.
- No `flash`, `erase`, `format`, `set_active`, GPT, `persist`, `modemst`, or
  other storage operation.
- The device must be in Recovery on the required serial before the script is
  run. The script may transition Recovery to the bootloader as part of its
  normal handoff.
- If the device hard-hangs, stop and advise holding the power button; do not
  retry this candidate.

## Operator observation

Before changing Wi-Fi state, record:

1. browser-reported logical viewport (expected to remain 375x812);
2. whether the keyboard's left and right edge buttons are fully visible;
3. whether the multitasking view remains visually normal;
4. whether taps near the left/right and top/bottom edges land on the intended
   controls.

The first Wi-Fi observation should be made as in 0385: do not toggle Wi-Fi or
switch networks before noting the icon and saved-network state.

## Ring decision rules

The new ring must match `marbletime=1797740429`. Accept the display witness only
when it contains:

```text
MARBLE FB FIT: logical=1125x2436 panel=1080x2400 mode=scale
```

0385's type-0 open records should remain present. A hollow Wi-Fi icon is still
valid for this round because the selector ABI and capability bits are not
changed here. The display result is judged independently from the Wi-Fi UI
contract.

