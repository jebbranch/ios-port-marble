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

The identity-matched ring confirms this exact boot:

- `MARBLE CFG1: marbletime=1797789826 ...` appears once; ring header is
  `SWEETLOG` v1, 4,194,304-byte ring, total 22,185, sequence 5. Ring
  counters are boot-local and correctly restarted from the preflight
  316,845/422 values.
- INFO call `0x42000601`, target `0x02000207`: transport `x0=0`, result
  `x1=1` (PIL/7 query available).
- PAS call `0x42000207`, ID 4: `x0=0`, `x1=0`, `supported=0`.
- PAS call `0x42000207`, ID 12: `x0=0`, `x1=0`, `supported=0`.
- Final marker: `calls=3 supported=0 unknown=0 firmware=0`.
- The exact `MARBLE PASQ1: PSCI SYSTEM_RESET after query` marker follows
  the result. After the handoff the target returned on adb as product marble,
  `boot_completed=1`, root-accessible Android (uptime 115.36 s at observation),
  so the reset request was followed by a normal Android boot. Ring was captured
  before asking Android to enter Recovery; current post-reset preflight confirms
  Recovery and unchanged HFSX geometry/free count.

The narrow conclusion is that TZ reports PAS 4 (MPSS) and PAS 12 (SLPI)
unsupported on this boot. INFO and both PAS calls returned transport success;
this is not an unknown/error result. It does not prove the physical devices do
not exist, but this standard PAS route does not authorize either peripheral.
No firmware was loaded and this is not modem, sensor, cellular, IOHID, or
CoreMotion bring-up.

Post-handoff read-only checks:
[`preflight-post-android.json`](preflight-post-android.json) and
[`preflight-post-reset.json`](preflight-post-reset.json).
The full raw/decoded ring is retained locally under `logs/` (ignored and not
committed because it contains userland IOKit trace data); the frozen identity
and the PASQ verdict above are the committed summary. There was exactly one
diagnostic launch, no retry, and no firmware-start attempt.
