# Wi-Fi SecureDT kSuccess=1 fix + MHI firmware transfer (#311) / boot83 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `38f0877`. Criteria were not edited after boot.

## Decision

**PASSED (`errno=0 milestone=5`)! Fixing `SecureDTLookupEntry()` / `SecureDTGetProperty()`
to check `XNU_DT_SUCCESS` (`1`) unlocked `SWEETFW1` RAMDisk firmware loading on real
QCA6490/WCN6855 hw2.1 hardware: `amss.bin`, `board-2.bin`, and `m3.bin` were
borrowed, `bhi-transfer` (`0x80000`) completed over PCIe/SMMU DMA, real PCIe
MSIs fired (`0x2d` = 45 observed), BHI transitioned to Mission/AMSS (`bhi-state
a=0x2`), and `ath11k` / `mac80211` reached `firmware-and-stack-ready a=0x4 b=0x2d`
(`stage=4`, `runtime exit errno=0 milestone=5`), followed by clean `PSCI
SYSTEM_RESET`.**

Captured device trace in [`../../logs/ring-wifi-fw-boot83-20261203.txt`](../../logs/ring-wifi-fw-boot83-20261203.txt):

```text
181: SWEET MARK: wifi runtime v1 embedded=1 admitted=1
363: SWEET MARK: wifi pcie v2 stage=3 id=0x110317cb subsystem=0x10817cb bar=0x60400004 bytes=0x200000 soc=0x400c1211 sub=0x1016d0e1
364: SWEET WIFI: cfg fw=3 mhi=30s drv=4
365-388: map-pcie, msi-cap a=0x50 b=0x5, map-smmu, smmu-banks a=0x4b b=0x1, wired-alloc, map-dma-wc a=0x8 b=0x49400000, smmu steps 1..7 (bank=74, slot=6), msi-poll-setup, bhi-state a=0 b=0, bme-enable a=0x4a b=0x6
389: SWEET WIFI RUNTIME: fw-inv a=0x2fbf b=0x3
390: SWEET WIFI FWDIAG: pre m=3 s=7 dt=1/1(16) w=6 pa=0x8426a8000 sz=0x2198000 mg=4545575331574654 v=1 c=31 o=24 se=0 rc=0 cg=0
391: SWEET WIFI RUNTIME: mhi-start a=0 b=0
393: SWEET WIFI FWFAIL: i=1 rc=-2 p=ath11k/WCN6855/hw2.1/firmware-2.bin s=7 se=0 lrc=-2
397: ... unentitled_ios_sim_launch=1 ... sweettime=1796289586
673: SWEET WIFI RUNTIME: firmware-borrow a=0x1 b=0x4c2000
675: SWEET WIFI RUNTIME: bhi-transfer a=0x80000 b=0xb9a74ae
676: SWEET WIFI RUNTIME: msi-observed a=0x1 b=0
818: SWEET WIFI RUNTIME: bhi-state a=0x2 b=0x8b9a74ae
984: SWEET WIFI RUNTIME: firmware-borrow a=0x2 b=0x6e6f10
985: SWEET WIFI RUNTIME: firmware-borrow a=0x3 b=0x6e6f10
986: SWEET WIFI RUNTIME: firmware-borrow a=0x4 b=0x6e6f10
988: SWEET WIFI RUNTIME: firmware-borrow a=0x5 b=0x411bc
1069: SWEET WIFI FWFAIL: i=2 rc=-2 p=wlan_mac.bin s=10 se=0 lrc=-2
1070: SWEET WIFI RUNTIME: firmware-and-stack-ready a=0x4 b=0x2d
1071: SWEET WIFI RUNTIME: transport-stop a=0 b=0x4
1085: SWEET WIFI RUNTIME: transport-retained a=0 b=0x6
1086: SWEET WIFI: runtime exit errno=0 milestone=5
1257: SWEET WIFI: PSCI SYSTEM_RESET
```

Note: `firmware-2.bin` (API-2 optional) and `wlan_mac.bin` (optional board MAC
file) returned expected `-ENOENT` (`-2`), zero `SWEET WIFI DRV:` errors occurred,
`WCOMB` (`w=6`) + `IOMallocData` (`cg=0`) worked on the first try without needing
fallback.

Budget after this attempt is **83/120**.

## Execution, preflight, and identity

- ADB preflight (`2aa26095`, `ro.product.device=marble`):
  - `userdata` (`/dev/block/sda33`): `start=24858624`, `size=470183896` sectors.
  - HFSX read-only header at `skip=53529600` (`+1024` byte offset):
    `sig=HX`, `ver=5`, `files=196621`, `folders=148228`,
    `blk_sz=4096`, `total_blks=4194304`, `free_blks=756340`;
    4KiB block SHA-256 `4a08499a66eadbfd2615f82f64378f43860d9589ba3dbe18abc54899c443b738`,
    512B header SHA-256 `55b45125397399169690c8d49950a981f62b99a4e67789f4dbb450e23008fea4`.
  - Pre-ring: `logs/raw/ring-wifi-fw-boot83-pre-20261203.bin`
    (`8b8a51448bf5853f849f52a72a434a2147e0fa1b191807192f065a7783b5766e`) and
    `logs/ring-wifi-fw-boot83-pre-20261203.txt` (`total=56299`, `seq=43`).
- Fastboot identity & boot:
  - `2aa26095`, `product: marble`, `max-download-size: 805306368`.
  - `Sending 'boot.img' (63596 KB) OKAY [1.498s]`, `Booting OKAY [0.107s]`, total `1.626s`.
- Post-boot raw ring: [`../../logs/raw/ring-wifi-fw-boot83-20261203.bin`](../../logs/raw/ring-wifi-fw-boot83-20261203.bin),
  4,198,400 bytes, SHA-256 `9bf45ce74ba1a15489deb8b46b660cdc4871540345a6b79385973bfd75e188de`.
  `SWEETLOG` v1, capacity 4,194,304, `total=57276`, `seq=42`.
- Decoded ring: [`../../logs/ring-wifi-fw-boot83-20261203.txt`](../../logs/ring-wifi-fw-boot83-20261203.txt),
  57,276 bytes, SHA-256 `b5055f676f628662a49e3c7dd62c76476bfc984d4d734660f019f683f035b961`.
  Line 397 matches `sweettime=1796289586` and `unentitled_ios_sim_launch=1`.

## Frozen gate assessment

| Gate | Outcome | Evidence |
| --- | --- | --- |
| Identity | Passed | Line 397 `sweettime=1796289586`, new `seq=42`, `total=57276`. |
| Isolation | Passed | Line 181 `embedded=1 admitted=1`; ADSP/touch/GLINK/GPU disabled; no GPU/GMU probe or panic. |
| Firmware inventory & borrow | Passed | Line 389 `fw-inv a=0x2fbf b=0x3`, line 390 `dt=1/1(16) w=6 se=0 rc=0`, lines 673/984-988 borrowed `amss.bin` (`0x4c2000`), `board-2.bin` (`0x6e6f10`), `m3.bin` (`0x411bc`). |
| BHI / MHI & Stack bring-up | Passed | Line 675 `bhi-transfer a=0x80000`, line 676 `msi-observed a=0x1`, line 818 `bhi-state a=0x2`, line 1070 `firmware-and-stack-ready a=0x4 b=0x2d` (`stage=4`, 45 MSIs), line 1086 `runtime exit errno=0 milestone=5`. |
| Auto-reboot & stability | Passed | Line 1257 `SWEET WIFI: PSCI SYSTEM_RESET` reset cleanly in ~2m20s; no kernel panic in window. |
