# 0398 CI admission and publication

## Run 522: rejected, not a boot candidate

- Commit: `90e4e07266cc10c70e6cf6aa665325c88e635368`, branch `interrupt`.
- Actions run: `50727280010`, build job `156532900472`.
- 2026-12-21 04:19:45–04:29:16 UTC (12:19:45–12:29:16 +08:00).
- `Build` succeeded; `Verify our patches applied` failed. The marker loop was
  not reached, so this run does not establish that kernel markers passed.
- The run used the workflow's old push default, `XNU_TARGET=osx`, not the
  iOS target used by the local 0396 source baseline.
- Two non-allowed repository patches were skipped:
  - `0365-marble-firmware-vulkan-slot.patch`: `corrupt patch at line 14`.
  - `0396-marble-pas-readonly-query.patch`: context failure at
    `bsd/dev/marble_adsp.c:43`.
- `0398-marble-compile-time-fixed-profile.patch` is logged as applying.
  This is patch-application evidence, not a passed marker/image/device gate.
- The existing `if: always()` nevertheless published a kernel to
  `kernel-latest`. Its release SHA-256 was
  `e7cc6471143ef932e28404f451b69c3aa7546ba318f3d1cf402b0162d875f13c`
  (17,977,368 bytes). **Do not use it as an admitted kernel.**

Authenticated job logs/artifact ZIPs were unavailable locally. Public release
diagnostics were downloaded instead and tied to the exact commit via the first
line of `build-error.txt`. Their digests match GitHub's release asset metadata:

| Saved evidence | SHA-256 |
|---|---|
| `run-50727280010/build-error.txt` | `2d0b73c91316bf1a913a8f45fc656339bc0198594165d95c07b66ca84e6649c9` |
| `run-50727280010/build-patch.txt` | `52e6a4a0d412dce90198ff751f12dd6f0a491fd593a693e7d55750461d8261b9` |

No kernel/image from run 522 was downloaded, packaged or booted. No device
access occurred during this CI investigation.

## Fail-closed workflow correction

- Kernel collection, kernel artifact upload and rolling publication require a
  successful build and patch/marker admission. Failure diagnostics/buildtree
  remain available separately.
- `interrupt` push builds explicitly default to the iOS ABI and use the isolated
  `kernel-profile` release for both kernel and diagnostics. Main and the
  historical `kernel-ios` release are not replaced by this branch.
- Published admitted kernels carry `BUILD-IDENTITY.txt` (commit, run, attempt,
  target, gate result) and `SHA256SUMS`.
- Full admission output is retained, including exact missing-marker or skipped
  patch errors. The obsolete M1 `marblebatt=0` expectation is corrected to the
  current source's `marblebatt=1`; substring tests use literal matching.
- YAML parsing and every embedded Bash block's syntax were checked locally.
  The skip allowlist is unchanged; 0361–0363 remain intentionally excluded.
- The numbered patch series now replays 0396 and 0365 onto their predecessor
  files. 0396 no longer depends on unversioned ADSP context; 0365's unified-diff
  hunk count is corrected.
- `local-validation.txt` and `replay-check.txt` are durable test outputs:
  strict profile PE ASan/UBSan, PASQ strict compile/tests, workflow YAML and
  embedded shell checks, 0396/0365 replay, and 0398 reverse/forward replay
  against the integrated XNU source all pass.
- Legacy kernels' `CPUS` environment override is restored and tested from a
  base `cpus=8` line to `CPUS=4`. Fixed-profile kernels still accept only 8.

The fixed-profile iOS-target build has not yet been rerun. The run-522 kernel
remains on `kernel-latest`; do not fetch it for this profile.

## Run 523: build/admission passed, collection failed closed

- Commit: `afc8f93fae366582e0090bc1cc210b2f7b99eebc`, run
  `50733179709` / #523.
- Build and `Verify our patches applied` both succeeded. Patch replay, strict
  host tests and expected kernel markers therefore passed in the iOS-target run.
- `Collect` then exited 1. Kernel artifact upload and release publication were
  skipped as required; no `kernel-profile` release was created. Build-tree and
  diagnostics artifacts uploaded, but GitHub did not permit anonymous ZIP
  download to inspect them.
- The next attempt copies the exact kernel file rather than recursively copying
  its containing directory, and retains a dedicated collection log. If that
  still fails, the exact failing command will be available as a run artifact.
  Do not use the unrelated `kernel-latest` asset.
