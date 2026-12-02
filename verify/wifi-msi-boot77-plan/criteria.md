# Wi-Fi MSI fallback / boot77 — frozen pre-boot criteria

## Scope and identity

- This is total RAM-only boot attempt **77**; budget before the attempt is
  **76/120**. Allow exactly one `fastboot boot` only after the operator
  explicitly authorizes this attempt and the device is attached. No retry,
  `flash`, `erase`, `format`, `set_active`, raw partition write, GPU probe,
  scan, association, or DHCP test.
- The latest host check on 2026-12-02 found no ADB or fastboot devices. Before
  any boot, verify expected serial `2aa26095` and product `marble` using the
  approved read-only ADB/fastboot identity checks. Cancel if either differs.
- Re-read the userdata/HFSX header and free-block count read-only before boot;
  preserve the result. No root or userdata writes are allowed.
- Candidate:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-boot77-candidate-20261202-final/wifi-0303-msi-boot77.img`.
  Android boot image v4, **65,122,304 bytes**, SHA-256
  `c27ca14a258b84aa87a6bace41d2ba1b4afdc8bf5053b0d31a7bebc4f3a47854`.
- Payload identity is `sweettime=1796193033`, `sweetwifi=3`; boot-args are
  **435 bytes**. The exact key `unentitled_ios_sim_launch=1` occurs once, and
  the erroneous `unentitled_ios_simulator` key is absent. Touch, ADSP, GLINK,
  GPU and shim GPU probes are disabled. `sweetreboot=1` does not guarantee an
  automatic reset; do not enable another subsystem to obtain a reset.
- Latest saved post-boot76 ring is
  `logs/raw/ring-wifi-boot76-20261202.bin` (4,198,400 bytes, total 11,470,
  sequence 2, no candidate identity). Before this attempt, pull and preserve a
  fresh pre-boot ring and record its total/sequence; do not treat the old ring
  as boot77 evidence.

## Local release gates (completed before this file was committed)

- The linked kernel SHA-256 is
  `b6d9d2f9287afd1973b622e0552d47c9774b2739632bb8c391f6a687278dd370`;
  it is the same reviewed fallback kernel used for boot76.
- The new payload was built from that kernel, the existing ADT and firmware
  blob. All 10 kernel segments were verified against the linked Mach-O.
  Android boot-image kernel body equals the shim Image, which ends with the
  exact payload.
- Static preflight passed: exact corrected tunable present once, typo absent,
  no duplicate boot-argument keys, 435-byte command line, required Wi-Fi/MSI
  markers and four Wi-Fi symbols present, shim `GPU_PROBE_LEVEL=0`.
- Positive and negative parser tests passed: the correct key is accepted and
  the misspelled key is rejected.
- Full static result:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-boot77-candidate-20261202-final/static-preflight.json`.

## Device evidence and decisions

| Gate | Required evidence | Failure or missing evidence |
| --- | --- | --- |
| Operator authorization | Explicit go-ahead for this one attempt after device reconnection | Do not boot without it |
| Bootloader identity | Expected serial `2aa26095` and product `marble` | Cancel before boot if either differs |
| Storage safety | Read-only HFSX signature `HX`, 4096-byte allocation blocks, expected volume/root geometry, and current free-block count | Stop on mismatch; no write/repair |
| Ring identity | Valid SWEETLOG window; `sweettime=1796193033`; total/sequence advanced from the fresh pre-boot snapshot | Stale, malformed, or missing identity invalidates the run; preserve logs |
| Isolation | Runtime embedded/admitted marker; touch and ADSP/GLINK disabled; no GPU/GMU/audio activity | Any unexpected subsystem activity invalidates the diagnostic |
| MSI capability | Exactly one `msi-cap` record with valid capability offset/MMC; no `ENOTSUP` exit at milestone 5 | Preserve capability chain and exact exit/milestone; do not retry |
| PCIe endpoint | Exactly one `wifi pcie v2 stage=3`: id `0x110317cb`, subsystem `0x010817cb`, BAR `0x60400000`, size `0x200000`, SoC `0x400c1211`, sub `0x1016d0e1` | Stop at the recorded stage; no SMMU/DMA-success inference |
| SMMU configuration | Configured step 7 on admitted CB74 and selected slot; BME enabled only after configuration | Busy/rejected/unexpected bank or abort is failure; no alternate bank |
| Actual transfer | Fresh `bhi-transfer` or `bhie-transfer` witness for the current retained DMA arena and sequence | Register readback or mission state alone is insufficient |
| Firmware/stack | `firmware-and-stack-ready`, transfer witness, and no configuration error | Missing witness, driver failure, or timeout is failure |
| Teardown | `transport-stop a=0`, `transport-retained a=0`, runtime exit errno 0 | Preserve exact error and last stage; no retry |
| Panic | Current-identity log without panic plus completed runtime outcome | Panic is failure; missing ring identity is not proof of no panic |

`sweetwifi=3` enters the stage-3 worker before the old phase-1/2 handoff
print. Configuration readback is not DMA evidence. This attempt does not claim
scanning, association, DHCP, or userland Wi-Fi availability.

Freeze this file in a local commit before the attempt. Record results separately
and do not revise the criteria after boot. If the device hangs, stop and ask the
operator to hold the power button; do not automatically retry.
