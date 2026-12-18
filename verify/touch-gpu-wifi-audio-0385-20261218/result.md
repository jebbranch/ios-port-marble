# Touch IRQ + GPU + Wi-Fi + audio · 0385 run result

## Launch

- Date: 2026-12-18.
- Frozen criteria: [`criteria.md`](criteria.md), commit `a016cc5`.
- Image: `images/touch-gpu-wifi-audio-0385-20261218.img`, 122,875,904 bytes,
  SHA-256 `5d8fa4806352d00083a9d2e45e688727fe87c47d0713ce89d4802cc4d7f3280a`.
- `marbletime=1797600519`, 588-byte KEEPALIVE command line.
- Exactly one `SERIAL=2aa26095 bash scripts/boot_interactive.sh
  images/touch-gpu-wifi-audio-0385-20261218.img` invocation. Recovery transitioned
  to bootloader; `fastboot boot` returned `Sending` and `Booting` `OKAY`.
  No flash/erase/format or other partition command was used.

## Device result

The operator reported a panic attributed to `launchd_cache_loader` and restarted
the device. It is now in Recovery. The read-only ring identity matches this
candidate: `marbletime=1797600519`, `SWEETLOG` v1, `total=46,599`,
`seq=5`; the decoded window is 46,599 bytes. Raw and decoded evidence are
`logs/raw/ring-touch-gpu-wifi-audio-0385-20261218.bin` and
`logs/ring-touch-gpu-wifi-audio-0385-20261218.txt`.

- `MARBLE CFG1` confirms `wpa=1`.
- `MARBLE WPA: config readback=0 bytes=64` and
  `MARBLE WPA: installer binary=0 job=0 config=0 bytes=780192 staged=1` show
  the staging writes reported success. The loader shim installed by this
  kernel was **50,904 bytes**. Its log uses `installed=0` as the write error
  code, so zero is success, not “not installed”.
- `MARBLE AUDIO: HAL staged binary=0 plist=0 bytes=87408/937` shows the new
  HAL and plist writes reported success. This is not an audible-output test.
- The ring has a launchd boot-args record but no successful
  `launchd_cache_loader` → `.real` / validated-cache handoff witness. The exact
  panic text is not present in the ring; the panic attribution is the
  operator's screen observation.
- Wi-Fi association/connectivity, audio latency/loudness, and interactive
  touch/GPU behavior were not scored after the reported panic. The ring also
  says `MARBLE TOUCH: disabled (marbletouch=0)` for the legacy touch path.

Postflight is read-only and passed: device `<your-device>`, product `marble`,
Recovery, HFSX `HX`, 4096-byte blocks, 4,194,304 total blocks, userdata geometry
unchanged, ring `total=46,599/seq=5`. Free blocks read 420,882 (preflight:
387,560); the HFS header hash changed during the boot. See
[`postflight.json`](postflight.json). The volume was not modified by log or
postflight collection.

## Root cause and next build

The candidate reused the 0384 kernel, whose embedded loader was not rebuilt for
this run. The ring proves it installed the 50,904-byte shim when `sweetwpa=1`
was enabled. That is the same un-signed shim size already associated with the
known `launchd_cache_loader` “not a platform binary” failure. The repository
history shows the later Metal-probe commits replaced the previously signed
Wi-Fi shim; the tracked 50,904-byte payload also failed `codesign` inspection
(`code object is not signed at all`). The previously validated Wi-Fi shim was
68,960 bytes with identifier `com.apple.launchd_cache_loader`.

The fix is to rebuild the current full station shim, sign it with the required
loader identity, embed those exact bytes in a newly linked Wi-Fi kernel, and
verify the signed identity and embedded length before packaging. Do not reuse
0385 or the 0384 kernel. A fresh one-shot criteria and preflight are required.

This consumes one shared attempt: Wi-Fi **85/120**, GPU **243/300**. No retry
was made.
