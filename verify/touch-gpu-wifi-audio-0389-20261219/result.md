# 0389 one-shot launch result · ring pending

Date: 2026-12-19. Branch: `interrupt`.

## Preflight and launch

- Frozen criteria: [`criteria.md`](criteria.md), latest pre-launch correction
  committed as `3f813ad`.
- Immediate read-only Recovery preflight:
  [`preflight-launch.json`](preflight-launch.json), committed as `936f091`.
- Preflight passed: product `marble`, Recovery state, userdata start/size
  `24858624 / 470183896` sectors, HFSX `HX`, 4096-byte blocks,
  4,194,304 total blocks, 393,887 free blocks. Pre-ring was
  `total=278275`, `seq=271`. These counters are boot-local and are recorded,
  not compared for cross-boot growth.
- Image:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0389-20261219/shim/shim-xnu.img`
- Image size / SHA-256: 122,892,288 bytes /
  `9e80e19fcba9edf3b003e416384637c718745390716a470611e719552a8a0f3e`.
  `marbletime=1797690084` occurred once; `marble-audio=1` occurred once;
  `marble-audio=3` and `marblereboot=1` were absent.
- Exactly one `scripts/boot_interactive.sh` invocation was made under the
  user's authorization. `fastboot boot` Sending and Booting both returned
  `OKAY`; the KEEPALIVE image was handed over. No flash, erase, format,
  partition, GPT, or modem-storage operation was issued.

## Operator observation so far

The operator reports that Wi-Fi appeared to connect and then disconnected on
its own, while the status-bar icon remained hollow. This is an operator
observation only; the device ring has not yet been collected, so it does not
establish whether the driver reached scan, authentication, address assignment,
or another stage. No SSID or password was shared.

The frozen criteria permit Wi-Fi toggle/scan observation only and disable
audio for this round. Further association attempts are not part of this
diagnostic. The operator has been asked to stop testing, return the device to
Recovery, and report when ready for ring collection.

## Pending evidence

After Recovery is confirmed, collect the ring under a unique 0389 label and
require the `marbletime=1797690084` identity plus the current-run
audio-skip/Wi-Fi witnesses. Record the post-ring total/sequence without a
cross-boot monotonicity requirement. Then decide whether MarbleAudio's CB74
reservation was removed and how far Wi-Fi progressed. 0389 is consumed and
must not be retried.

Budgets after this launch: Wi-Fi **89/120**, GPU **247/300**.
