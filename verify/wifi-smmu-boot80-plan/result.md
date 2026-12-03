# Wi-Fi SMMU SCTLR.M=0 idle check + register dump / boot80 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `3966f4d`. Criteria were not edited after boot.

## Decision

**SMMU `CB74` (`slot=6`) stage-1 configuration, `msi-poll-setup`, `bme-enable`,
and `mhi-start` SUCCEEDED; `nw_wifi_start()` failed before driver stage 1
because `sweet_wifi_runtime.c` never bound a `nw_control_transport` (`driver-start-failed a=0xfffffff0`, `-EBUSY`).**

Captured device trace in [`../../logs/ring-wifi-smmu-boot80-20261203.txt`](../../logs/ring-wifi-smmu-boot80-20261203.txt):

```text
362: SWEET MARK: wifi pcie v2 stage=3 id=0x110317cb subsystem=0x10817cb bar=0x60400004 bytes=0x200000 soc=0x400c1211 sub=0x1016d0e1
363: SWEET WIFI RUNTIME: map-pcie a=0x60400000 b=0x200000
364: SWEET WIFI RUNTIME: msi-cap a=0x50 b=0x5
365: SWEET WIFI RUNTIME: map-smmu a=0x15000000 b=0x4000
369: SWEET WIFI RUNTIME: smmu-banks a=0x4b b=0x1
370: SWEET WIFI RUNTIME: wired-alloc a=0x8000000 b=0x4000
373: SWEET WIFI RUNTIME: map-dma-wc a=0x8 b=0x48c00000
379: SWEET WIFI RUNTIME: smmu a=0x1 b=0x4a0080
382: SWEET WIFI RUNTIME: smmu a=0x2 b=0x4a0006
383: SWEET WIFI RUNTIME: smmu a=0x3 b=0x4a0006
386: SWEET WIFI RUNTIME: smmu a=0x5 b=0x4a0006
388: SWEET WIFI RUNTIME: smmu a=0x6 b=0x4a0006
389: SWEET WIFI RUNTIME: smmu a=0x7 b=0x4a0006
391: SWEET WIFI RUNTIME: msi-poll-setup a=0x50 b=0x70
393: SWEET WIFI RUNTIME: bhi-state a=0 b=0
394: SWEET WIFI RUNTIME: bme-enable a=0x4a b=0x6
395: SWEET WIFI RUNTIME: mhi-start a=0 b=0
397: SWEET WIFI RUNTIME: driver-start-failed a=0xfffffff0 b=0
398: SWEET WIFI RUNTIME: transport-stop a=0x5 b=0
400: SWEET WIFI RUNTIME: transport-retained a=0x5 b=0x6
401: SWEET WIFI: runtime exit errno=5 milestone=5
```

Significance:
1. **SMMU `CB74` configured completely on hardware**: steps `1` (`SNAPSHOT`) → `2`
   (`CONTEXT_CHECK`, `M=0`) → `3` (`CONTEXT`) → `5` (`ATS_UNAVAILABLE`) → `6`
   (`INSTALL` on `slot=6`) → `7` (`CONFIGURED`) all passed for `CB74` (`0x4a`).
   `CB74` readbacks (`CBA2R=1`, `CBAR=0x1f300`, `TCR2`, `TTBR0/1`, `TCR`, `MAIR0/1`,
   `TLBSYNC`, `SCTLR=0x27`/`0xc00027`, `S2CR`, `SMR`) all passed on real Silicon.
2. **Pre-driver PCIe / MSI / BHI checks & BME passed**: `msi-poll-setup a=0x50 b=0x70`,
   `bhi-state a=0 b=0` (`EE=0`), `bme-enable a=0x4a b=0x6`, `mhi-start`.
3. **Exact failure root cause inside `nw_wifi_start()` (`-16` / `-EBUSY`, `stage=0`)**:
   - `transport-stop a=0x5 b=0` shows `nw_wifi_stats.stage == 0`, meaning
     `nw_wifi_start()` failed before reaching `ath11k_pci_init()`.
   - In `nw_wifi_ath11k.c:71`, `lx_init_cfg80211_init()` → `cfg80211_init()` →
     `nl80211_init()` (`nw_cfg80211_control.c:413`) calls `nw_wifi_control_bind(&dispatch)`.
   - `nw_wifi_control_bind()` (`nw_control.c:134`) rejects with `NW_CONTROL_NOT_READY`
     when `transport.send == NULL`, and `nl80211_init()` returns `-EBUSY` (`-16` =
     `0xfffffff0`).
   - Unlike `MarbleWifiRuntime.cpp:204` (`controlStart()` calling
     `nw_wifi_control_transport_set()`), `sweet_wifi_runtime.c` never registered
     a `nw_control_transport` before calling `nw_wifi_start()`.
   - Clean teardown ran as expected: `transport-retained a=0x5 b=0x6` disabled BME
     and masked `WIFI_MSI_EN` while preserving DMA backing.

Budget after this attempt is **80/120**.

## Execution, preflight, and identity

- ADB recovery preflight (`2aa26095`, `marble` / `Redmi Note 12 Turbo` / `xiaomi_sm8475`):
  - `userdata` (`/dev/block/sda33`) geometry: `start=24858624`, `size=470183896` sectors.
  - HFSX read-only header at `skip=53529600` (`+1024` byte offset):
    `signature=HX`, `version=5`, `file_count=196613`, `folder_count=148237`,
    `allocation_block_size=4096`, `total_blocks=4194304`, `free_blocks=739162`;
    4KiB block SHA-256 `1e2e7933dae9b06d29c5dca23030ac4a3ec7780c1ed8595b18a2ae9b7c8eadad`,
    512B header SHA-256 `0559a5ff3079df084a003abb0e3545d9ba4c07c19be0d297792fbe0afc596fda`.
  - Pre-ring: `logs/raw/ring-wifi-smmu-boot80-pre-20261203.bin`
    (`8150b0c10e424f2a7b4d32f6e2fee0064049b9116fafb47c233c636c61f60d34`) and
    `logs/ring-wifi-smmu-boot80-pre-20261203.txt` (`total=115569`, `seq=130`).
- Fastboot identity & boot:
  - `2aa26095`, `product: marble`, `max-download-size: 805306368`.
  - Log: [`../../logs/boot-wifi-smmu-boot80-20261203.log`](../../logs/boot-wifi-smmu-boot80-20261203.log)
    (`Sending 'boot.img' (63596 KB) OKAY [1.507s]`, `Booting OKAY [0.107s]`, total `1.646s`).
- Post-boot raw ring: [`../../logs/raw/ring-wifi-smmu-boot80-20261203.bin`](../../logs/raw/ring-wifi-smmu-boot80-20261203.bin),
  4,198,400 bytes, SHA-256 `262742f67f255a371b6584387418503c342ea585be20d91867dc4b0d40ce5fe0`.
  SWEETLOG v1, capacity 4,194,304, `total=122234`, `seq=0`.
- Decoded ring: [`../../logs/ring-wifi-smmu-boot80-20261203.txt`](../../logs/ring-wifi-smmu-boot80-20261203.txt),
  122,234 bytes, SHA-256 `41ebbb6c092c8daf873321e72b8c27fbc786046eadfd007e8b054d8f77a202d3`.
  Line 416 matches `sweettime=1796276452` and `unentitled_ios_sim_launch=1`.

## Frozen gate assessment

| Gate | Evidence and verdict |
| --- | --- |
| Identity | Passed (`sweettime=1796276452`, `total=122234`, valid SWEETLOG v1). |
| Isolation | Passed: `embedded=1 admitted=1` (181), touch disabled (159–160), audio/ADSP disabled (183–184), GPU=0, no GPU/GMU activity. |
| Endpoint & MSI | Passed: line 362 endpoint IDs, line 363 `map-pcie a=0x60400000 b=0x200000`, line 364 `msi-cap a=0x50 b=0x5`. |
| SMMU commit | Passed: `CB74` (`0x4a`) steps `1,2,3,5,6,7` all passed; `slot=6` installed and active. |
| DMA / Firmware / MHI | Partial pass / Stopped in `nw_wifi_start()`: `msi-poll-setup` (391), `bhi-state a=0 b=0` (393), `bme-enable a=0x4a b=0x6` (394), `mhi-start` (395) all ran; `nw_wifi_start()` exited `-16` (`-EBUSY`) at stage 0 due to unbound `nw_control_transport`. |
| Completion / stability | `transport-stop` & `transport-retained` (398, 400) cleanly quiesced BME/MSI; no kernel panic in window; `launchd`, `SpringBoard` (1860, 1915) ran cleanly. |
