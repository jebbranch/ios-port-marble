# Wi-Fi capability diagnostic / boot78 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `83c5b17`; corrected preflight: [`preflight-20261203-corrected.md`](preflight-20261203-corrected.md),
commit `50dee7a`. Criteria were not edited after boot.

## Decision

**Diagnostic observation SUCCEEDED; Wi-Fi MSI capability gate FAILED (`msi-32bit`).**
The new capability rejection instrumentation captured the exact failure on hardware:

```text
SWEET MARK: wifi pcie v2 stage=3 id=0x110317cb subsystem=0x10817cb bar=0x60400004 bytes=0x200000 soc=0x400c1211 sub=0x1016d0e1
SWEET WIFI RUNTIME: map-pcie a=0x60400000 b=0x200000
SWEET WIFI CAPS: reject=msi-32bit offset=0x50 raw=0x10a7005 errno=45
SWEET WIFI: runtime exit errno=45 milestone=5
```

Decoded PCI MSI capability at config offset `0x50` (`raw=0x010a7005`):
- Capability ID: `0x05` (PCI_CAP_ID_MSI), next pointer: `0x70`.
- Message Control: `0x010a`:
  - Bit 7 (`1 << 23` in dword): `0` → **32-bit MSI address capable only** (no 64-bit addressing).
  - Bits [3:1] (`(v >> 17) & 7`): `5` → `2^5 = 32` vectors (`MMC=5`).
  - Bit 8 (`1 << 24` in dword): `1` → per-vector masking capable.

This proves QCA6490/WCN6855 exposes a 32-bit 32-vector MSI capability and that the
local `!(v & (1u << 23))` check in `capabilities()` (absent from FoXLinne's
`MarbleWifiRuntime.cpp:179–183`, while `nw_pci.c:39–43` already handles 32-bit MSI)
blocked both boot77 and boot78 before `map-smmu`.

Budget after this attempt is **78/120**.

## Execution and identity

- Candidate:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-caps-boot78-candidate-20261202/wifi-0303-msi-boot78.img`
  (`sweettime=1796204471`).
- Fastboot log: [`../../logs/boot-wifi-caps-boot78-20261203.log`](../../logs/boot-wifi-caps-boot78-20261203.log)
  (`Sending 'boot.img' (63596 KB) OKAY [1.497s]`, `Booting OKAY [0.107s]`, total `1.636s`).
- Post-boot raw ring: [`../../logs/raw/ring-wifi-caps-boot78-20261203.bin`](../../logs/raw/ring-wifi-caps-boot78-20261203.bin),
  4,198,400 bytes, SHA-256 `0746a4ae9d12750599f5a7624b1a29b2bd1af5ca45594ede1aec9f1e4e907b32`.
  SWEETLOG v1, capacity 4,194,304, `total=104660`, `seq=58` (advanced from preflight `seq=52`, fits within capacity).
- Decoded ring: [`../../logs/ring-wifi-caps-boot78-20261203.txt`](../../logs/ring-wifi-caps-boot78-20261203.txt),
  104,660 bytes, SHA-256 `8f09c9edce8311eb27d94df883453046ea6c494b31cefca3c800cbff0355a6e0`.
  Line 386 matches `sweettime=1796204471` and `unentitled_ios_sim_launch=1`.

## Frozen gate assessment

| Gate | Evidence and verdict |
| --- | --- |
| Identity | Passed (`sweettime=1796204471`, `seq=58`, `total=104660`). |
| Isolation | Passed: `embedded=1 admitted=1` (181), touch disabled (159–160), audio/ADSP disabled (180, 183–184), GPU=0, no GPU/GMU activity. |
| Endpoint | Passed: line 362 `id=0x110317cb subsystem=0x10817cb bar=0x60400004 bytes=0x200000 soc=0x400c1211 sub=0x1016d0e1`; masked `0x60400000` (363). |
| Refusal witness | Passed diagnostic capture / Failed MSI gate: line 364 `reject=msi-32bit offset=0x50 raw=0x10a7005 errno=45` before line 365 `runtime exit errno=45 milestone=5`; no `map-smmu` or transfer. |
| Userland / panic | No kernel panic in window; `launchd`, `SpringBoard`, keys and haptics ran normally. |
