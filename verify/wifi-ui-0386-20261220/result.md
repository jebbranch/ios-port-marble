# Wi-Fi UI + framebuffer fit · 0386 launch result

Date: 2026-12-20. Branch: `interrupt`.

## Launch and identity

- 0386 was launched once with
  `SERIAL=2aa26095 bash scripts/boot_interactive.sh
  out/wifi-ui-0386-20261220/shim-xnu.img`.
- The script moved Recovery to the bootloader and issued one RAM-only
  `fastboot boot`; Sending and Booting both returned `OKAY`.
- The device returned to Recovery. Ring identity
  `marbletime=1797740429` matches. SWEETLOG v1 reports `total=321916`,
  `seq=306`.
- Raw ring SHA-256:
  `abc52452cfa83d4a1f5e577a707b2b27158a2bfe7b3f679dac393277598df902`.
- No flash, erase, format, GPT, partition, `persist`, or modem-storage
  operation was issued.

## Display and touch result

The ring contains the fit witness:

```text
MARBLE FB FIT: logical=1125x2436 panel=1080x2400 mode=scale
```

The scale path is active, and the userland logical canvas remains 375x812
points. The operator reported that touch was incorrect and the UI could not be
tested; 0386 is consumed and must not be relaunched.

The source review found the exact cause. The HID event coordinates must be
normalized to 16.16 over the physical panel. 0386 instead computed
`x * logicalWidth / panelWidth` as if it were already normalized, omitting the
final divide by logical width; that produced values up to about 1125 instead
of 65536. The same error applied vertically. The ring contains 180 raw touch
down/up records, but those records log panel input pixels, not the computed
normalized HID event values, so they do not independently prove the bad output.

0387 corrects the mapping to `x / 1080` and `y / 2400` in 16.16, keeping the
digitizer panel coordinate independent of display-canvas scaling. The fit
display path, Wi-Fi user-client probe and all other boot profile settings are
unchanged.

## Wi-Fi

The operator could not exercise Wi-Fi UI behavior because touch was unusable.
The ring confirms `en0` came up, but this round is not counted as a user-level
Wi-Fi result and does not update the 0385 conclusion about the hollow icon.

