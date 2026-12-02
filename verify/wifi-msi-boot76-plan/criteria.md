# Wi-Fi MSI fallback / boot76 — frozen pre-boot criteria

## Scope and identity

- This is total RAM-only boot attempt **76**; budget before the attempt is
  **75/120**. Allow exactly one `fastboot boot`; no retry, `flash`, `erase`,
  `format`, `set_active`, raw partition write, GPU probe, scan, association,
  or DHCP test. Stop and preserve evidence on any failure or hang.
- Use the existing marble research device and `$SERIAL`. ADB read-only identity
  checks reported `ro.boot.hardware.sku=marble`,
  `ro.boot.product.hardware.sku=marble`, `ro.board.platform=taro`,
  `ro.soc.model=SM7475`, and `/sys/devices/soc0/machine_name` beginning with
  `Marble ... SM7475` (`soc_id=591`). The Android marketing model/fingerprint
  strings differ; before boot, fastboot must independently report product
  `marble` for the expected serial or the run is cancelled.
- Candidate:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-candidate-20261202/wifi-0303-msi-20261202.img`.
  Android boot image v4, **65,122,304 bytes**,
  SHA-256 `50a4f0b319b3ef9b0fccf45d552d889e613351b4d1178b10b158ee4d18dfadc1`.
- Payload identity: `sweettime=1796182798`, `sweetwifi=3`, boot-args 434 bytes.
  Touch, ADSP, GLINK, GPU and shim GPU probes are disabled; `sweetreboot=1` is
  present but automatic reset is **not guaranteed**. Do not enable another
  subsystem to obtain a reset.
- Pre-boot SWEETLOG was preserved at
  `logs/raw/ring-wifi-boot76-pre-20261202.bin` (4,198,400 bytes), decoded total
  111,023, sequence 71, old identity `sweettime=1796120360` from boot 75. This
  is the baseline, not evidence about the new candidate.
- Read-only userdata/HFS check on 2026-12-02: HFSX signature `HX`, allocation
  block size 4096, total blocks 4,194,304, free blocks 745,827. The live header
  was read from the expected root offset; no userdata or root writes occurred.

## Local release gates (completed before this file was committed)

- Candidate SHA and type match the recorded image. Raw kernel SHA-256 is
  `ff17c1087de6c3c9c5423cc154cf8b8db89a9057576a8da4859dac531b2c646d`;
  CNTP instruction occurs exactly once at `0x10be348` and is NOP only in the
  packaged kernel copy, whose SHA-256 is
  `b6d9d2f9287afd1973b622e0552d47c9774b2739632bb8c391f6a687278dd370`.
- Payload rebuild is byte-identical; the Android boot-image kernel body equals
  the shim Image, which ends with that payload. No duplicate boot-argument keys.
- All 93 cumulative workflow markers and Wi-Fi runtime/MSI strings are present;
  `_sweet_wifi_runtime_start`, `_nw_wifi_start`, `_sweet_wifi_smmu_commit`, and
  `_sweet_wifi_init` are linked.
- Bundle audit has 109 wireless objects, zero missing imports, duplicate
  definitions, or XNU collisions. Five adapters recompile byte-identically to
  the bundle, and the bundle equals the staged link input. Runtime strict
  syntax, XNU hook verifier, 0299/0300 replay, handoff host model (4 cases), and
  PCIe embedded host model (23 cases) passed.
- Full static result:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-candidate-20261202/static-preflight.json`.

## Device evidence and decisions

| Gate | Required evidence | Failure or missing evidence |
| --- | --- | --- |
| Bootloader identity | Expected serial and product `marble` before the one `fastboot boot` | Cancel before boot if either differs |
| Ring identity | Valid SWEETLOG window; new `sweettime=1796182798`; total/sequence advanced from the preserved baseline | Stale, malformed, or missing identity invalidates the run; preserve logs |
| Isolation | Runtime embedded/admitted marker; touch and ADSP disabled; no GPU/GMU/audio activity | Any unexpected subsystem activity invalidates the diagnostic |
| MSI capability | Exactly one `msi-cap` record with a valid capability offset/MMC; no `ENOTSUP` exit at milestone 5 | Preserve capability chain and exact exit/milestone; do not retry |
| PCIe endpoint | Exactly one `wifi pcie v2 stage=3`: id `0x110317cb`, subsystem `0x010817cb`, BAR `0x60400000`, size `0x200000`, SoC `0x400c1211`, sub `0x1016d0e1` | Stop at the recorded stage; no SMMU/DMA-success inference |
| SMMU configuration | Configured step 7 on admitted CB74 and selected slot; BME enabled only after configuration | Busy/rejected/unexpected bank or abort is a failure; no alternate bank |
| Actual transfer | Fresh `bhi-transfer` or `bhie-transfer` witness for the current retained DMA arena and sequence | Register readback or mission state alone is insufficient |
| Firmware/stack | `firmware-and-stack-ready`, transfer witness, and no config error | Missing witness, driver failure, or timeout is failure |
| Teardown | `transport-stop a=0`, `transport-retained a=0`, runtime exit errno 0 | Preserve exact error and last stage; no retry |
| Panic | Current-identity log without panic plus a completed runtime outcome | Panic is failure; absence of a log is not proof of no panic |

`sweetwifi=3` enters the stage-3 worker before the old phase-1/2 handoff print;
that earlier handoff marker alone is not a failure criterion. Configuration
readback is not DMA evidence. This attempt does not claim scanning, association,
DHCP, or userland Wi-Fi availability.

Freeze this file in a local commit before the attempt. Record results separately;
do not revise these criteria after boot. If the device hangs, stop and ask the
operator to hold the power button; do not automatically retry.
