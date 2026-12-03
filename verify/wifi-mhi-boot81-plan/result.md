# Wi-Fi control transport bind + driver error logs + sweetreboot / boot81 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `6e854a0`. Criteria were not edited after boot.

## Decision

**`nw_wifi_control_bind()` PASSED, `ath11k_pci_init()` entered MHI power-up,
and `sweetreboot=1` PSCI `SYSTEM_RESET` auto-reset cleanly in ~2.5 min;
`mhi_fw_load_handler()` failed to borrow `amss.bin` from `sweet_wifi_firmware_get()`
(`Error loading firmware: -2` / `failed to power up mhi: -110`).**

Captured device trace in [`../../logs/ring-wifi-mhi-boot81-20261203.txt`](../../logs/ring-wifi-mhi-boot81-20261203.txt):

```text
366: SWEET MARK: wifi pcie v2 stage=3 id=0x110317cb subsystem=0x10817cb bar=0x60400004 bytes=0x200000 soc=0x400c1211 sub=0x1016d0e1
367: SWEET WIFI RUNTIME: map-pcie a=0x60400000 b=0x200000
368: SWEET WIFI RUNTIME: msi-cap a=0x50 b=0x5
369: SWEET WIFI RUNTIME: map-smmu a=0x15000000 b=0x4000
370: SWEET WIFI RUNTIME: smmu-banks a=0x4b b=0x1
371: SWEET WIFI RUNTIME: wired-alloc a=0x8000000 b=0x4000
374: SWEET WIFI RUNTIME: map-dma-wc a=0x8 b=0x49600000
375: SWEET WIFI RUNTIME: smmu a=0x1 b=0x4a0080
378-384: smmu steps 2,3,5,6,7 (bank=74, slot=6 configured); launchd boot-args sweettime=1796279143
385: SWEET WIFI RUNTIME: msi-poll-setup a=0x50 b=0x70
386: SWEET WIFI RUNTIME: bhi-state a=0 b=0
387: SWEET WIFI RUNTIME: bme-enable a=0x4a b=0x6
388: SWEET WIFI RUNTIME: mhi-start a=0 b=0
413: SWEET WIFI DRV: 3 Error loading firmware: -2
414: SWEET WIFI DRV: 4 failed to power up mhi: -110
415: SWEET WIFI DRV: 3 failed to start mhi: -110
416: SWEET WIFI DRV: 3 failed to power up :-110
417: SWEET WIFI DRV: 3 failed to create soc core: -110
418: SWEET WIFI DRV: 3 failed to init core: -110
419: SWEET WIFI DRV: 3 failed to register ath11k pci driver: -110
420: SWEET WIFI DRV: 3 wifi: driver start failed: -110
421: SWEET WIFI RUNTIME: driver-start-failed a=0xffffff92 b=0
422: SWEET WIFI RUNTIME: transport-stop a=0x5 b=0x1
423: SWEET WIFI RUNTIME: transport-retained a=0x5 b=0x6
424: SWEET WIFI: runtime exit errno=5 milestone=5
1236: SWEET WIFI: PSCI SYSTEM_RESET
```

Significance:
1. **`nw_wifi_start()` passed stage 0 → stage 1 (`ath11k_pci_init()` / MHI)**:
   binding `nw_control_transport` resolved `-16` (`-EBUSY`) cleanly. `transport-stop`
   now reports `b=0x1` (`nw_wifi_stats.stage == 1`).
2. **`ath11k_pci_probe()` reached `mhi_fw_load_handler()`**:
   PCIe claim, WCN6855 hw2.1 SoC detection, MSI allocation, SRNG/CE setup,
   QMI service init, and `ath11k_mhi_start()` all progressed into `mhi_fw_load_handler()`
   (confirming valid MHI execution environment on the endpoint).
3. **`SWEET WIFI DRV:` exposed the exact failure**:
   `mhi-src/boot.c:543` printed `Error loading firmware: -2` (`-ENOENT`), and
   `firmware-borrow` never fired once (`sweet_wifi_firmware_get()` returned non-zero
   without diagnostic logging on failure, which `lx_request_firmware()` turns into `-ENOENT`).
   Payload `out/marble-adsp.payload` was verified intact (`RAMDisk = (0x8426a8000, 0x2198000)`
   matching `seg[10]` starting with `SWEETFW1`). Next step must instrument
   `sweet_wifi_firmware` / `firmware()` failure path directly so exact `scan_blob` /
   `copy_from_phys` / `IOMallocData` reason is observed on hardware.
4. **`sweetreboot=1` worked hands-free**:
   After 15s grace window (`launchd` + userland processes recorded), line 1236
   issued `SWEET WIFI: PSCI SYSTEM_RESET` and reset the device back to TWRP/ADB
   within ~2.5 minutes total.

Budget after this attempt is **81/120**.

## Execution, preflight, and identity

- ADB recovery preflight (`2aa26095`, `marble` / `Redmi Note 12 Turbo`):
  - `userdata` (`/dev/block/sda33`): `start=24858624`, `size=470183896` sectors.
  - HFSX read-only header at `skip=53529600` (`+1024` byte offset):
    `signature=HX`, `version=5`, `file_count=196626`, `folder_count=148241`,
    `allocation_block_size=4096`, `total_blocks=4194304`, `free_blocks=740152`;
    4KiB block SHA-256 `03b5e7e7ab82b4e1f912561bb1e9fbecab077c4019f4293750787d9019eb2c1f`,
    512B header SHA-256 `aff70653d439b5a07f0f41d640c94cdb816d33e7fec483f47e4375a0855f2a6b`.
  - Pre-ring: `logs/raw/ring-wifi-mhi-boot81-pre-20261203.bin`
    (`262742f67f255a371b6584387418503c342ea585be20d91867dc4b0d40ce5fe0`) and
    `logs/ring-wifi-mhi-boot81-pre-20261203.txt` (`total=122234`, `seq=172`).
- Fastboot identity & boot:
  - `2aa26095`, `product: marble`, `max-download-size: 805306368`.
  - Log: [`../../logs/boot-wifi-mhi-boot81-20261203.log`](../../logs/boot-wifi-mhi-boot81-20261203.log)
    (`Sending 'boot.img' (63596 KB) OKAY [1.507s]`, `Booting OKAY [0.107s]`, total `1.627s`).
- Post-boot raw ring: [`../../logs/raw/ring-wifi-mhi-boot81-20261203.bin`](../../logs/raw/ring-wifi-mhi-boot81-20261203.bin),
  4,198,400 bytes, SHA-256 `cb108d826281e465adc42e10257f34b2f927cfd94322c514eb3b74668e92f589`.
  SWEETLOG v1, capacity 4,194,304, `total=55566`, `seq=0`.
- Decoded ring: [`../../logs/ring-wifi-mhi-boot81-20261203.txt`](../../logs/ring-wifi-mhi-boot81-20261203.txt),
  55,566 bytes, SHA-256 `e1f19964751043081fdc509d209d20dd3e8db10d700b17a0ff68c5ca417aebc7`.
  Lines 381–382 match `sweettime=1796279143` and `unentitled_ios_sim_launch=1`.

## Frozen gate assessment

| Gate | Evidence and verdict |
| --- | --- |
| Identity | Passed (`sweettime=1796279143`, `total=55566`, valid SWEETLOG v1). |
| Isolation | Passed: `embedded=1 admitted=1` (181), touch disabled (159–160), audio/ADSP disabled (183–184), GPU=0, no GPU/GMU activity. |
| Endpoint, MSI & SMMU | Passed: `map-pcie`, `msi-cap a=0x50 b=0x5`, `CB74`/`slot=6` configured, `msi-poll-setup`, `bme-enable`, `mhi-start`. |
| Driver start & Firmware DMA | Advanced to stage 1 (`ath11k_pci_init()` → `mhi_fw_load_handler()`); failed at `Error loading firmware: -2` → `-110` (`-ETIMEDOUT`) with zero `firmware-borrow` hits. |
| Auto-reboot & stability | Passed: line 1236 `SWEET WIFI: PSCI SYSTEM_RESET` reset device automatically in ~2.5 min; no kernel panic in window. |
