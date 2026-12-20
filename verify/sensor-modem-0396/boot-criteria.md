# 0396 one-shot reset-and-collect criteria

Date: 2026-12-21 (Asia/Taipei). This freezes the user-requested auto-reset
variant of 0396. It supersedes the prior no-startup boundary only for this one
explicitly authorized diagnostic launch.

## Exact diagnostic behavior

- Boot-args add `marblereboot=1` to the frozen M1 profile while keeping
  `marblepasq=1 marbleadsp=0`; do not add Wi-Fi, GPU/Metal, audio, Torch, or
  DPU activation flags.
- The PASQ-only branch runs first, performs bounded standard-SMC64
  INFO/PAS queries for PAS 4 and 12, writes the result line, and syncs it.
- Because the ordinary `marblereboot` reset sites are gated by other workers
  such as audio, Wi-Fi, GPU, or GLINK (all disabled here), the PASQ branch
  explicitly checks `marblereboot==1`, appends and syncs
  `MARBLE PASQ1: PSCI SYSTEM_RESET after query`, then invokes the existing
  PSCI SYSTEM_RESET function ID. It does not enter ADSP firmware handling.
- The reset decision helper is covered by strict ASan/UBSan tests for values
  0, 1, and 2. Final-image static preflight requires the reset arg and its
  marker exactly once.

## One-device procedure

1. Commit this criteria and the final image/static-preflight evidence.
2. Read-only preflight the intended device identity/product, fastboot
   availability, userdata geometry, HFSX signature/block geometry/free count,
   and ring baseline. If these do not match the established marble baseline,
   stop without boot.
3. Execute exactly one `fastboot -s <device> boot <image>`; no `flash`, erase,
   slot, partition, or modem-state writes. Wait for the image's own reset.
4. Read the ring from Recovery and establish freshness using a valid ring
   header, the frozen `marbletime` in `MARBLE CFG1`, and this candidate's new
   PASQ witnesses. SWEETLOG total/sequence restart at zero on every kernel
   boot; they need not exceed the previous boot's values. A completed query
   requires its begin/return/result chain and the reset marker before reset.
   A pre-call witness without its return is partial failure evidence only;
   it does not establish PAS support or a completed reset.
5. Never retry this image automatically. A missing or mismatched ring is
   inconclusive; report it and ask before another boot.

This is a baseband capability query, not modem bring-up. PAS 4/12 support is
only a TZ-reported bit; it does not prove MPSS/SLPI firmware can boot or that
cellular service works. Sensor codec host tests likewise do not prove SLPI,
IOHID, or CoreMotion runtime support.

## Launch preflight

At 2026-12-21 02:27 local time, the read-only Recovery preflight passed:
product marble, established userdata geometry, HFSX `HX`, block size 4096,
total blocks 4194304, free blocks 367066, SWEETLOG total/sequence 316845/422.
The exact final-image static preflight and strict PASQ ASan/UBSan host test
were rerun before handoff. Evidence: [`preflight-launch.json`](preflight-launch.json).
