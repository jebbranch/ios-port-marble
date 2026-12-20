# 0396 read-only PAS support query · frozen pre-build criteria

Date: 2026-12-21 (Asia/Taipei). Target: XNU 8796 / iOS 16.7.16.
This is a host-build criterion only. It does not authorize a device boot.

## Single diagnostic axis

Add only `marblepasq=1` to the enabled UFS root profile. The existing shared
ADSP worker sees this gate before parsing `marbleadsp` or invoking any ADSP
helper, issues a bounded scalar-only Qualcomm SCM query for PAS IDs 4 (MPSS)
and 12 (SLPI), logs the complete transport/result distinction to the ring,
then terminates. No SLPI or MPSS start is attempted.

The INFO `IS_CALL_AVAILABLE(2/7)` request precedes both support queries.
`PAS_IS_SUPPORTED` uses standard SMC64, `arginfo=1`, and ID in x2. Only
transport `x0=0` with result `x1` equal to zero/nonzero resolves unsupported/
supported. An error, busy, WAITQ response, unavailable command, or exhausted
interrupted continuation is **unknown**, never a negative. Each SMC call gets
at most 16 attempts, and only x0=1 uses the Qualcomm A6 resume token. No busy
retry or WAITQ flow is entered. There are no buffer/PA arguments.

The `begin` marker and ring sync precede each SCM sequence. Per-call results
and a final `firmware=0` marker are written directly to the persistent ring.
If a call faults before returning, the missing `ret`/`done` line is the
failure witness. Runtime ring evidence is required to conclude anything.

## Explicit non-goals and safety

- Do not enter `PAS_INIT_IMAGE`, `PAS_MEM_SETUP`, `PAS_AUTH_AND_RESET`,
  `PAS_SHUTDOWN`, modem power/rails, firmware parsing, DMA, or metadata access.
- Do not claim ordinary low-memory ownership. The low-PA metadata gate remains
  closed for all firmware initialization.
- Do not enable SLPI sensor lifecycle, Wi-Fi runtime, audio, GPU/Metal,
  Torch, or DPU experimentation. Use the M1 safe profile with no Wi-Fi/GPU/
  audio enable flags; bootargs must stay at or below 590 bytes.
- Retain only the baseline launch/root/logging/userland options and
  `marblepasq=1`; do not make an SCM result-dependent change in this image.
- No `fastboot`, device reads/writes, firmware extraction, CI push, or publish
  before the user sees the passing image preflight and explicitly handles the
  requested startup.

## Required host gates

1. Exact PASQ source block passes strict Clang `-Wall -Wextra -Wformat=2
   -Werror` plus ASan/UBSan tests for INFO unavailable/error, supported and
   unsupported results, unknown transport errors, interrupted A6 continuation,
   bounded exhaustion, and opt-in-off.
2. `0396-marble-pas-readonly-query.patch` is generated from its committed
   integrated-source baseline, applies with `git apply --check -p1` on a clean
   baseline, and produces byte-identical source.
3. Project replay / patch checker, existing relevant host regressions, full
   XNU link, unique marker gate, and image static preflight all pass.
4. Raw kernel has exactly one CNTP_CTL opcode; image kernel has only its
   one-instruction NOP replacement. All payload kernel segments must equal
   their exact post-fixup source bytes.
5. `marblepasq=1` and the final result marker are each exactly once in kernel
   and final image. Final image/ADT/RAMDisk hashes and lengths are recorded.

No runtime result or start permission is implied by these criteria.
