# Touch IRQ + GPU/Metal + Wi-Fi + audio · 0387 launch record

## Launch

- Date: 2026-12-19.
- Frozen criteria: [`criteria.md`](criteria.md), commit `44fbf5c`.
- Immediate read-only device preflight: [`preflight-launch.json`](preflight-launch.json),
  commit `2a64700`.
- Image:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0387-20261219/touch-gpu-wifi-audio-0387-20261219.img`
- Image size / SHA-256: 122,892,288 bytes /
  `5508b2685defa0b60e93bc9dcd0235f109f138d1f3366702dd2fbe41b0b7304d`.
- `marbletime=1797617160`; command line 588 bytes; KEEPALIVE; eight CPUs.
- Immediate preflight matched product `marble`, Recovery, partition geometry,
  HFSX `HX` / 4096-byte blocks / 4,194,304 total blocks, and the frozen image
  hash. Free blocks were 398,332; pre-ring was `total=411398`, `seq=1688`.
- Exactly one invocation:

  ```bash
  SERIAL="$SERIAL" bash scripts/boot_interactive.sh \
    /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0387-20261219/touch-gpu-wifi-audio-0387-20261219.img
  ```

- The boot script transitioned from Recovery to bootloader and used the
  RAM-only `fastboot boot` operation. `Sending 'boot.img' (120012 KB)` returned
  `OKAY` in 2.875 s; `Booting` returned `OKAY` in 0.109 s; total 3.063 s.
  No flash, erase, format, slot, partition or modem-storage command was issued.
- The script reported the image handed over as a KEEPALIVE boot. At this
  record, the operator's on-device test is pending and no new ring has been
  collected. Handoff is not proof of a completed iOS userland boot or Wi-Fi
  readiness.

## Pending operator test

The user should report Wi-Fi toggle behavior, scan results, association,
address assignment and real connectivity. Touch, UI rendering and a brief
low-volume audio check may also be reported. Do not share Wi-Fi credentials.
When testing is complete, return the device to Recovery so the new ring can be
pulled and accepted only if its `marbletime=1797617160` matches this image and
its counters advance past the preflight snapshot.

Count this launch once: Wi-Fi **87/120**, GPU **245/300**. Do not retry 0387.
