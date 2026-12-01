# Wi-Fi 0303 / boot75 — frozen pre-boot criteria

## Scope and identity

- Budget before this attempt: **74/120**. One RAM-only `fastboot boot` attempt;
  no automatic retry, flash, host-side raw partition write, GPU probe, scan,
  association, or DHCP. The existing kernel persists its diagnostic ring.
- Target is the existing marble research device; use `$SERIAL` in commands.
- Candidate: `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-0303-candidate-20261201/wifi-0303-20261201.img`.
- Exact image: 65,122,304 bytes; `sweettime=1796120360`; cmdline 435 bytes.
- Runtime selection: `sweetwifi=3`; `sweettouch=0 marble_touch=0 sweetadsp=0
  sweetglink=0 sweetgpu=0`; shim `GPU_PROBE_LEVEL=0`.
- `sweetreboot=1` is present but does **not** guarantee automatic reset: the
  ADSP/GLINK and GPU paths containing reset calls are disabled. Do not enable
  those subsystems to obtain reset. If necessary, ask the operator to return
  manually after observing the result; a hang calls for holding power.
- Pre-boot ring identity: `sweettime=1795187571`, total 251619, sequence 393;
  preserved under `logs/raw/ring-wifi-boot75-pre-20261201.bin`.

## Local release gates (completed before this file is committed)

- Unpatched CNTP instruction occurs exactly once at `0x10be348`; patched
  candidate equals the original except for that four-byte NOP replacement.
- Entire payload rebuilt from the patched kernel, ADT, cmdline and firmware
  equals the candidate payload. Android v4 kernel body equals the built shim
  Image, which ends with that exact payload. No duplicate boot-argument keys.
- All 93 cumulative workflow markers and the runtime/handoff/PCIe/SMMU
  markers are present. Three runtime entry symbols are present.
- Actual linked hook equals the stub's source; syntax-only `clang -Wall
  -Wextra -Wformat=2 -Werror` succeeds for embedded=0 and embedded=1.
- All five adapters pass syntax checks with those warnings. Recompiling each
  current adapter yields bytes identical to its object in the linked bundle;
  that bundle equals the staged link input.
- Live userdata geometry checked read-only; HFSX volume header signature `HX`,
  allocation block size 4096, total blocks 4194304, free blocks 732381. No root
  rewrite or installation is performed.

## Device evidence and decisions

| Gate | Required evidence | Failure or missing evidence |
| --- | --- | --- |
| Identity | Raw SWEETLOG valid window and decoded bytes agree; observed sweettime matches 1796120360 | Stale or missing identity invalidates any success claim; preserve data |
| Isolation | `wifi runtime v1 embedded=1 admitted=1`; touch and ADSP disabled; no active GPU/GMU/audio probe | Refusal or cross-subsystem activity is a failed or invalid diagnostic |
| PCIe endpoint | Exactly one `wifi pcie v2 stage=3` record, id `0x110317cb`, subsystem `0x010817cb`, BAR `0x60400000`, size `0x200000`, SoC `0x400c1211`, sub `0x1016d0e1` | Stop at the recorded milestone; no DMA-success inference |
| SMMU configuration | Runtime checkpoints progress through configured step 7, bank 74, selected slot; BME enabled only afterwards | Busy bank, rejected configuration, unexpected bank, or abort is a failed gate; no fallback bank |
| Actual transfer | Fresh `bhi-transfer` or `bhie-transfer` witness for the current retained DMA arena and sequence | Register readback or mission state alone is insufficient |
| Firmware/stack | `firmware-and-stack-ready` plus transfer witness, no cfg error | Driver failure/timeout/missing witness remains failure |
| Teardown | `transport-stop a=0`, `transport-retained a=0`, and `runtime exit errno=0` | Preserve exact error and last stage; do not retry |
| Panic | Current-identity log without panic plus completed runtime outcome | Panic is failure; absence of a log is not proof of no panic |

Missing stage-3 handoff marker alone is not a failure: this boot hook enters
the worker before the old phase-1/2 handoff print. PCIe stage=3 and runtime
markers are the applicable witnesses. The phase-2-only scorer is not valid
for this run.

Freeze this file in a local commit **before** the attempt. Results belong in a
separate file and must not revise these criteria. Device networking and GPU
remain unclaimed irrespective of this diagnostic's outcome.
