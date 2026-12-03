# Wi-Fi boot-arg firmware/MHI/reset/log diagnostics (#310) / boot82 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `ef93c16`. Criteria were not edited after boot.

## Decision

**`boot82` pinpointed the exact root cause of `boot81`/`boot82` firmware `-2`:
`SWEET WIFI FWDIAG: pre m=3 s=1 dt=1/0(0)` proved `SecureDTLookupEntry()` returned
`1` (`kSuccess = 1` in `pexpert/pexpert/device_tree.h`, vs `kError = -1`), and
`sweet_wifi_firmware.c` checked `!= 0` instead of `!= 1`. Every other stage
(`SWEET WIFI: cfg fw=3 mhi=30s drv=4`, MSI/SMMU/BME, `SWEET WIFI MHI1/MHI2`,
`SWEET WIFI FWFAIL`, and `sweetreboot=1` PSCI `SYSTEM_RESET`) worked as designed.**

Captured device trace in [`../../logs/ring-wifi-fw-boot82-20261203.txt`](../../logs/ring-wifi-fw-boot82-20261203.txt):

```text
181: SWEET MARK: wifi runtime v1 embedded=1 admitted=1
362: SWEET MARK: wifi pcie v2 stage=3 id=0x110317cb subsystem=0x10817cb bar=0x60400004 bytes=0x200000 soc=0x400c1211 sub=0x1016d0e1
363: SWEET WIFI: cfg fw=3 mhi=30s drv=4
364-378: msi-cap, map-smmu, wired-alloc, map-dma-wc, smmu steps 1..7 (bank=74, slot=6), msi-poll-setup, bhi-state, bme-enable
380: SWEET WIFI RUNTIME: fw-inv a=0 b=0x3
381: SWEET WIFI FWDIAG: pre m=3 s=1 dt=1/0(0) w=0 pa=0 sz=0 mg=0000000000000000 v=0 c=0 o=0 se=-2 rc=-2 cg=0
382: SWEET WIFI RUNTIME: mhi-start a=0 b=0
386: SWEET WIFI FWFAIL: i=1 rc=-2 p=ath11k/WCN6855/hw2.1/firmware-2.bin s=1 se=-2 lrc=-2
410: ... unentitled_ios_sim_launch=1 ... sweettime=1796287283
421: SWEET WIFI FWFAIL: i=2 rc=-2 p=ath11k/WCN6855/hw2.1/amss.bin s=1 se=-2 lrc=-2
422: SWEET WIFI DRV: 3 Error loading firmware: -2
423: SWEET WIFI DRV: 4 failed to power up mhi: -110
430: SWEET WIFI MHI1: start-fail cmd=0x100406 msien=0xffffffff msist=0 ctrl=0 st=0
431: SWEET WIFI MHI2: start-fail ee=0 bhst=0 err=0 d=0/0/0
432: SWEET WIFI FWDIAG: start-fail m=3 s=1 dt=1/0(0) w=0 pa=0 sz=0 mg=0000000000000000 v=0 c=0 o=0 se=-2 rc=-2 cg=0
433: SWEET WIFI RUNTIME: driver-start-failed a=0xffffff92 b=0
434: SWEET WIFI RUNTIME: transport-stop a=0x5 b=0x1
435: SWEET WIFI RUNTIME: transport-retained a=0x5 b=0x6
436: SWEET WIFI: runtime exit errno=5 milestone=5
1245: SWEET WIFI: PSCI SYSTEM_RESET
```

Root-cause verification against `out/kernel.wifi.adsp` and `dxb/xnu/pexpert/pexpert/device_tree.h`:
- `device_tree.h:127-129` defines `kError = -1`, `kSuccess = 1`.
- `_SecureDTLookupEntry` (`0xfffffe0007ada5d8`) returns `w0 = 1` on success (`0xfffffe0007ada7c8`), while `_scan_blob` (`0xfffffe0007be9048`) executed `cbnz w8` (`!= 0`), rejecting `dt=1` at step 1 before calling `SecureDTGetProperty` or mapping `RAMDisk`.
- Payload verification confirmed `/chosen/memory-map/RAMDisk` was present in `out/marble-adsp.payload` at `ADT 0x32fc360` with `['0x8426a8000', '0x2198000']`.

Budget after this attempt is **82/120**.

## Execution, preflight, and identity

- ADB preflight (`2aa26095`, `ro.product.device=marble`):
  - `userdata` (`/dev/block/sda33`): `start=24858624`, `size=470183896` sectors.
  - HFSX read-only header at `skip=53529600` (`+1024` byte offset):
    `sig=HX`, `ver=5`, `files=196613`, `folders=148230`,
    `blk_sz=4096`, `total_blks=4194304`, `free_blks=756333`;
    4KiB block SHA-256 `245a817825970aa230b721dd5f275818facf93289eeae55056ca92fd3070babe`,
    512B header SHA-256 `bbad3023cdded8f446e7109ef2304ffb83eddfa23689cecb446acb2a9df39617`.
  - Pre-ring: `logs/raw/ring-wifi-fw-boot82-pre-20261203.bin`
    (`cb108d826281e465adc42e10257f34b2f927cfd94322c514eb3b74668e92f589`) and
    `logs/ring-wifi-fw-boot82-pre-20261203.txt` (`total=55566`, `seq=35`).
- Fastboot identity & boot:
  - `2aa26095`, `product: marble`, `max-download-size: 805306368`.
  - `Sending 'boot.img' (63596 KB) OKAY [1.496s]`, `Booting OKAY [0.107s]`, total `1.630s`.
- Post-boot raw ring: [`../../logs/raw/ring-wifi-fw-boot82-20261203.bin`](../../logs/raw/ring-wifi-fw-boot82-20261203.bin),
  4,198,400 bytes, SHA-256 `8b8a51448bf5853f849f52a72a434a2147e0fa1b191807192f065a7783b5766e`.
  `SWEETLOG` v1, capacity 4,194,304, `total=56299`, `seq=43`.
- Decoded ring: [`../../logs/ring-wifi-fw-boot82-20261203.txt`](../../logs/ring-wifi-fw-boot82-20261203.txt),
  56,299 bytes, SHA-256 `6cc789a838f5781da8f4e89da438520feca0dcf3d8445f6acf2ca19cba0f4a21`.
  Line 410 matches `sweettime=1796287283` and `unentitled_ios_sim_launch=1`.

## Frozen gate assessment

| Gate | Outcome | Evidence |
| --- | --- | --- |
| Identity | Passed | Line 410 `sweettime=1796287283`, new `seq=43`, `total=56299`. |
| Isolation | Passed | Line 181 `embedded=1 admitted=1`; ADSP/touch/GLINK/GPU disabled; no GPU/GMU probe or panic. |
| Config & Inventory | Passed | Line 363 `SWEET WIFI: cfg fw=3 mhi=30s drv=4`, line 380 `fw-inv a=0 b=0x3`, line 381 `SWEET WIFI FWDIAG: pre ... dt=1/0(0)`. |
| Firmware borrow & MHI | Root cause captured | `dt=1` showed `SecureDTLookupEntry()` returned XNU `kSuccess` (`1`), rejected by `!= 0` check before reading `RAMDisk` (`boot83` fix: check `!= 1`). |
| Auto-reboot & stability | Passed | Line 1245 `SWEET WIFI: PSCI SYSTEM_RESET` reset cleanly in ~2m10s; no kernel panic in window. |
