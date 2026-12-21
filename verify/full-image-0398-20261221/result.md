# Full-feature play image — launch result

Date: 2026-12-21 (CST).

## Handoff

- Device read-only preflight passed immediately before launch:
  state `device` (Android/root), product `marble`, HFSX `HX`,
  4096-byte blocks, 4,194,304 total blocks, 368,274 free blocks,
  pre-ring `total=1112357 / seq=3907`
  ([`preflight-launch.json`](preflight-launch.json)).
- One RAM-only handoff was performed:

```bash
SERIAL=2aa26095 bash scripts/boot_interactive.sh images/shim-full-0398-20261221.img
```

- `Sending 'boot.img' (117820 KB)` → `OKAY [2.747s]`;
  `Booting` → `OKAY [0.107s]`; total 2.890 s.
- No `fastboot flash`, `erase`, `format`, slot, GPT, `persist` or `modemst`
  operation was performed.

## Post-handoff observation

- Within 5 seconds the Android adb serial `2aa26095` disappeared from
  `adb devices` and `fastboot devices` became empty, while the existing
  wireless adb entry remained (unrelated network endpoint).
- macOS USB enumeration then reported:
  - `Marble iOS (USB Ethernet)`
  - `Vendor ID: 0x1209`, `Product ID: 0x0001`
  - `Manufacturer: ios-marble`
- This is the expected iOS USB-Ethernet descriptor from the booted marble iOS
  image; the device left the bootloader and entered the KEEPALIVE iOS boot.
- The image has no automatic reset (`marblereboot=1` absent). It stays in iOS
  for interactive play until the operator manually reboots.

## Budget note

The user explicitly requested this as a play boot that does not consume any
budget. Wi-Fi / GPU research counters were therefore left unchanged. The
matching ring (`marbletime=1797852007`) was not pulled because pulling it
requires leaving iOS / rebooting and the image is intentionally still running.
