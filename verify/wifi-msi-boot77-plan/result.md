# Wi-Fi MSI fallback / boot77 — result

Date: 2026-12-02 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `9d91bdd`; criteria were not edited after boot.

## Decision

**FAIL at the MSI-capability gate; no SMMU/DMA or firmware-transfer result.**
This is a current-identity run, not the stale boot76 ring. Correcting the
launch argument allowed launchd and SpringBoard/backboardd to run. The captured
window contains no kernel panic or repeated launchd WRONG_PLATFORM panic;
screen appearance and the reason for returning to recovery were not reported.
Successful userland execution is not proof of Wi-Fi success.

Exactly one RAM-only boot was sent after the operator said `直接启动吧`.
Budget after this attempt is **77/120**. Do not repeat boot77 or automatically
start boot78.

## Execution and identity

- Read-only preflight: [`preflight-20261202.md`](preflight-20261202.md).
  HFSX `HX`, allocation blocks 4096 bytes, total blocks 4194304, free blocks
  745827. Expected device serial and fastboot product `marble` matched.
- Image:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-boot77-candidate-20261202-final/wifi-0303-msi-boot77.img`.
  Size 65,122,304 bytes; SHA-256
  `c27ca14a258b84aa87a6bace41d2ba1b4afdc8bf5053b0d31a7bebc4f3a47854`.
  Identity `sweettime=1796193033`; cmdline 435/590 bytes; correct
  `unentitled_ios_sim_launch=1` present.
- Command: `fastboot -s "$SERIAL" boot <candidate-above>`.
  [`../../logs/boot-wifi-msi-boot77-20261202.log`](../../logs/boot-wifi-msi-boot77-20261202.log)
  records Sending OKAY (1.497 s), Booting OKAY (0.107 s), total 1.643 s.
- At 17:22:07 the host saw no ADB/fastboot device. At 17:25:31 it saw the
  expected device in recovery, product `marble`. No extra boot/mode-switch
  command was issued during result collection.
- Pulled with `SERIAL="$SERIAL" bash scripts/pull_logs.sh wifi-boot77-20261202`.
  Raw: [`../../logs/raw/ring-wifi-boot77-20261202.bin`](../../logs/raw/ring-wifi-boot77-20261202.bin),
  4,198,400 bytes, SHA-256
  `e831e90083b33e2bac52153b994a57a2c1ee08eec9df41dda1f9ddbc01f11a87`.
  SWEETLOG v1, capacity 4,194,304, total 106288, sequence 52; both counters
  advanced from preboot total 11470 / sequence 2. The complete window fits
  within capacity (no wrap).
- Decoded: [`../../logs/ring-wifi-boot77-20261202.txt`](../../logs/ring-wifi-boot77-20261202.txt),
  106,288 bytes, SHA-256
  `178e32a883e2f34056c412429447025957b8b14154995e866f752403206ec9b6`.
  Line 383 contains the matching identity and corrected full cmdline.

## Frozen gate assessment

| Gate | Evidence and verdict |
| --- | --- |
| Authorization / identity / storage | Passed per preflight and execution checks above. |
| Ring identity | Passed: valid complete window, matching sweettime, total/sequence advanced. |
| Isolation | Runtime `embedded=1 admitted=1` (line 181); touch disabled (159–160), audio/ADSP disabled (180, 183–184); cmdline GLINK/GPU zero; no GPU/GMU activity found. ADSP's fixed message says `sweetadsp=1` even on the disabled path; it is not a parameter readback. |
| PCIe endpoint | One stage-3 line (367): id `0x110317cb`, subsystem `0x10817cb`, raw BAR `0x60400004`, bytes `0x200000`, SoC `0x400c1211`, sub `0x1016d0e1`. **Literal frozen BAR requirement `0x60400000` is not met.** Runtime masks BAR flags to `0x60400000` (line 368), consistent with the expected address; this interpretation does not revise the frozen criterion. |
| MSI capability | **Failed**: zero `msi-cap` records; line 369 is `runtime exit errno=45 milestone=5`. |
| SMMU / actual transfer / firmware | Not reached: no `map-smmu`, configured step 7, BHI/BHIE transfer or `firmware-and-stack-ready` witness. |
| Teardown / runtime outcome | Failed: errno 45, not 0; no `transport-stop` or `transport-retained` records. |
| Panic | No kernel-panic record in this current-identity window; Wi-Fi runtime completed with error. Userland `dasd` SIGABRT is present and is not the launchd panic. This does not establish what happened after the captured window. |

## Local source diagnosis and rejected inferences

`vendor/foxlinne-wifi/xnu/sweet_wifi_runtime.c:447–475` walks the PCI capability
chain. Its remaining ENOTSUP guard at line 463 rejects a duplicate MSI
capability, an offset above `0xf0`, or a capability without 64-bit addressing
(dword bit 23). `msi-cap` is recorded only after that guard.
The call to `capabilities()` is before `map-smmu` (lines 519–521). The other
ENOTSUP return, SMMU ID checking, is after `map-smmu`; that marker is absent.
With the audited kernel and complete retained window, the evidence therefore
points to the remaining MSI-capability guard before SMMU setup, not to ath11k's
vector allocation. The capability dword/offset was not logged before refusal,
so **do not choose a specific guard operand as proven**.

- Hypothesis: fixing the 32-vector precheck suffices to reach fallback →
  current-identity boot77 still refuses before `msi-cap` → remaining guard
  needs local investigation; fallback execution is still unproved.
- Hypothesis: missing markers mean an old ring or the boot76 launchd failure →
  matching identity, advancing counters and running SpringBoard/backboardd →
  this is a new, scoreable MSI refusal.
- Hypothesis: ENOTSUP proves MSI hardware or SMMU/DMA failure → refusal precedes
  those paths and lacks capability fields → neither inference is supported.
- Hypothesis: BAR value mismatch means a different endpoint/address → raw BAR
  includes flags and runtime shows the masked address → retain the literal
  frozen-gate failure while recording the normalized interpretation separately.

Next work is local inspection/instrumentation of the capability rejection,
including logging the actual offset/dword/reason before returning. No new
device boot, alternate SMMU bank or relaxed DMA gate is authorized by this
result. A later attempt requires a new candidate, completed local gates,
independently frozen criteria and a new operator go-ahead.
