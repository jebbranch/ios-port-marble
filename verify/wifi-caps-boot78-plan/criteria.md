# Wi-Fi capability rejection / boot78 — pre-boot criteria

2026-12-02, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **78**, budget before attempt **77/120**. This file is
preparation, not authorization. Require an explicit operator go-ahead for this
new attempt, the expected research device serial (`$SERIAL`) and product
`marble`, and a fresh read-only storage/ring preflight. At most one RAM-only
`fastboot boot`; no retry, flash/erase/format/set_active, raw partition writes,
GPU probe, scan, association or DHCP test. If hung, stop and ask the operator
to hold the power button. Existing XNU ring/userland filesystem persistence
remains configured; the host must not write raw partitions.

Candidate:
`/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-caps-boot78-candidate-20261202/wifi-0303-msi-boot78.img`.
Android boot image v4, 65,122,304 bytes, SHA-256
`79517abdd6e99804e8f411a6f30ffa2c087dea7fae508b0357f7d3ae8211ddad`.
Identity `sweettime=1796204471`, `sweetwifi=3`, 435-byte cmdline, exact
`unentitled_ios_sim_launch=1` once. Touch, audio/ADSP, GLINK and GPU remain
isolated; shim GPU probes are zero. `sweetreboot=1` does not guarantee reset.

Runtime change versus boot77 is rejection instrumentation only: preserve
all capability guards, allocator behavior, SMMU allowlist (CB74), BME gates
and transfer requirements. Local gates and source/reference comparison:
[`../wifi-caps-local-20261202/result.md`](../wifi-caps-local-20261202/result.md).
Raw kernel SHA-256 `2b59927ecb54202336427281703063ea8ad89bf991df9456169fc536556cf77e`;
patched SHA-256 `6fbcc497f46fe8da42254cb511d5f7cf43b9392209d7d9059c064efe71ea567f`.

## Preflight and identity gates

- Reconfirm expected serial and `marble` identity before switching mode,
  and serial/product again in fastboot. Cancel on mismatch.
- Read HFSX signature `HX`, 4096-byte allocation blocks, expected userdata/root
  geometry and current free-block count; preserve the values. Boot77's prior
  volume values are total blocks 4194304/free blocks 745827; the free count
  may change during userland execution. Stop on geometry/signature mismatch;
  no automatic storage repair.
- Preserve a fresh pre-ring under a distinct label. The last saved boot77
  ring has total=106288, seq=52; it is historical comparison only.
- Post-ring must be a valid SWEETLOG window with `sweettime=1796204471`.
  Record total/sequence and compare with preflight; counters may reset across
  boots, so only identity plus current diagnostic witnesses can establish
  freshness. Missing identity is unscoreable even if lengths/counts change.

## Device decisions

| Gate | Required evidence / decision |
| --- | --- |
| Isolation | One runtime `embedded=1 admitted=1`; correct cmdline with touch/ADSP/GLINK/GPU zero, disabled touch/audio/ADSP paths and no unexpected GPU/GMU/audio activity. The fixed disabled-ADSP text is not a boot-arg readback. Unexpected activity invalidates the diagnostic. |
| Endpoint | Exactly one PCIe stage3 line: id `0x110317cb`, subsystem `0x010817cb`, raw BAR `0x60400004`, size `0x200000`, SoC `0x400c1211`, sub `0x1016d0e1`; runtime masked address `0x60400000`. This new table distinguishes BAR flags/address; boot77's frozen literal criterion remains unchanged. |
| Refusal witness | If capability parsing fails, exactly one complete `SWEET WIFI CAPS: reject=... offset=... raw=... errno=...` record before matching runtime exit; no `map-smmu` or transfer after that refusal. Missing/truncated diagnostic is instrumentation failure, not a hardware conclusion. |
| ENOTSUP explanation | `msi-duplicate`: prior MSI accepted then a second MSI; `msi-offset`: capability id 5 and offset > `0xf0`; `msi-32bit`: id 5, legal offset and dword bit23 clear. Decode actual values, never infer them from errno alone. |
| Other capability errors | `pointer` / `cycle` use the preceding link/header raw word; `read-all-ones` uses `0xffffffff`; `pcie-duplicate` / `pcie-offset` name their precise rejection; `msi-missing` / `pcie-missing` mean traversal ended without that capability. Preserve exact errno and last milestone. |
| Unexpected capability acceptance | Require `msi-cap` and exact MMC; do not count capability acceptance as actual vector allocation or successful fallback. Preserve subsequent stages under the existing guards; do not select another bank or alter configuration interactively. |
| SMMU / DMA, if reached | Configured step7 on admitted CB74 before BME; fresh retained-arena/sequence BHI/BHIE transfer witness; `firmware-and-stack-ready`. Configuration readback or mission state alone is insufficient. |
| Successful downstream completion, if reached | `transport-stop a=0`, `transport-retained a=0`, runtime errno0 and no driver-fatal, timeout or kernel panic. Missing evidence is not success. |
| Userland / panic | Record user observation and current-identity logs separately. A repeat launchd panic or other kernel panic is failure; no panic text alone does not establish stability beyond the saved window. |

A fully captured, decoded refusal is a successful **diagnostic observation**
but still a Wi-Fi gate failure. It does not prove MSI delivery, fallback,
firmware, scanning or networking. Preserve evidence and stop after this one
attempt; subsequent implementation changes require a new candidate and plan.
