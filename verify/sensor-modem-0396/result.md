# 0396 PASQ one-shot launch and runtime result

Date: 2026-12-21 (Asia/Taipei).

## Frozen inputs and one-shot handoff

- Launch criteria/preflight commit: `ecf081c`.
- Image SHA-256:
  `4b7b72552edb61dbc001268a40fd4530717bc7e5959f7bda2873d42978760ebe`.
- Frozen identity: `marbletime=1797789826`, boot line 366/590 bytes.
- Recovery read-only preflight passed before transition to bootloader:
  [`preflight-launch.json`](preflight-launch.json). HFSX was `HX`, block size
  4096, total/free blocks 4194304/367066; pre-ring total/sequence 316845/422.
- Target fastboot product was rechecked as marble, and the image hash was
  rechecked immediately before handoff.
- Exactly one RAM-only `fastboot -s <your-device> boot <image>` executed at
  02:29:57–02:29:59 +08:00. Sending `OKAY` (2.513 s), Booting `OKAY`
  (0.108 s), fastboot total 2.660 s, host elapsed 2.682 s, exit code 0.
  No flash/erase/format/slot/modem-state command was issued.
- Raw host handoff evidence: [`launch-fastboot.txt`](launch-fastboot.txt).

This consumes one independent PASQ diagnostic boot (1 authorized / 1 used /
0 retries). Existing subsystem budgets remain Wi-Fi 96/120, GPU 254/300,
audio paused at 73/120: none of those activation profiles is enabled here.

## Runtime

Handoff succeeded. The device's own reset and an identity-matched ring have
not yet been observed. PAS 4/12 support remains unknown; no modem/SLPI
firmware was requested. No automatic second launch is authorized.
