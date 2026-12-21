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

The fixed-profile iOS-target build has run once under #523; its kernel was not
collected/published. The run-522 kernel remains on `kernel-latest`; do not fetch
it for this profile.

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

## Run 524: iOS build, admission and publication passed

- Commit `c8f98cb440cf8aa691c757b9c7b7ee38999b2980`, run
  `50734810781` / #524, attempt 1, completed successfully at 2026-12-21
  05:31:38 UTC (13:31:38 +08:00).
- Build and patch gate passed. The gate's numbered-patch replay tests, strict
  PE/profile and PASQ host tests, 0398 marker check, and literal M1 marker check
  passed. The Wi-Fi job was skipped as this is the iOS-target profile branch.
- Collect, diagnostics/buildtree artifact upload and kernel publication passed.
  `BUILD-IDENTITY.txt` says `target: ios release: kernel-profile` and
  `patch_gate: passed`.
- Raw release kernel is 17,609,432 bytes, SHA-256
  `128653ea2ac569f31f0e1f40365ef99d7920a390a28ce3959d066bca8bde84e4`.
  This matches the GitHub release asset digest and `SHA256SUMS`. After the
  unique CNTP site at raw offset `0x490388` was replaced with NOP, patched
  kernel SHA-256 is
  `bebc3aa173f2a80b63e0b18cc15e2b54260fd01950e17ac478212825e9f89c37`.
- Rebuilt the iOS 16.7.16/20H392 Route-A prelink from this exact patched kernel:
  13 kexts, 391,106 relocations, 0 uncatchable, 0 missing kernel symbols,
  0 targets outside the blob, and 0 extra `kmod_info` entries. Outputs are
  48,185,344 B `prelink.bin`, 6,257,728 B `prelink.rel`, and 2,106,587 B
  `prelink.plist`. The one-count difference from 0396's old relocation table is
  why it was regenerated.
- Release and build outputs are in `out/fixed-profile-0398-ci524/`. The
  `mkimage.sh` package and new fixed-profile static preflight passed; no device
  access or boot occurred. The image SHA-256 is
  `256c095482ad70d1e053a1764571d2301f295c77241642fa9ae6066fc885b726`,
  107,896,832 bytes. The exact preflight report is
  [`static-preflight-0398-ci524.json`](static-preflight-0398-ci524.json).
- The profile-only path was added to the existing static checker, and the
  legacy 0396 PASQ invocation was rerun successfully
  (`0396-checker-regression.json`). Frozen next-image criteria are in
  [`criteria.md`](criteria.md); do not repeat `marblepasq=1`.
- Result and next-action boundary: [`result.md`](result.md).
