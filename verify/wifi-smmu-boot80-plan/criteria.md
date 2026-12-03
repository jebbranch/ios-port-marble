# Wi-Fi SMMU SCTLR.M=0 idle check + register dump / boot80 — pre-boot criteria

2026-12-03, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **80**, budget before attempt **79/120**. Operator explicitly
authorized testing after confirming device identity (`确认，然后确认设备无误后直接测试即可`).
Require expected research device serial (`2aa26095`) and product `marble`,
read-only HFSX preflight, and fresh pre-ring before sending at most one RAM-only
`fastboot boot` via `scripts/boot_one.sh`. No retry, flash/erase/format/set_active,
raw partition writes, GPU probe, scan, association or DHCP test. If hung, stop
and ask the operator to hold the power button.

Candidate:
`images/shim-iosroot-adsp.img` (built from GitHub Actions run `47041830680`,
titled `xnu #308 (workflow_dispatch)`, commit `1463ec5` + local
`scripts/fetch_wifi_kernel.sh 47041830680` + `scripts/mkimage.sh`).
- Android boot image: 65,122,304 bytes, SHA-256
  `46a6545b4e009d6765d7e6338ad53cd2282fc38f6a35ea05d70eb3a500dfc42d`.
- Raw Actions `kernel.wifi`: SHA-256
  `40dc5a8efc059d9ce64f2a772bad3e8987600fbb2b26bfa27309be167b68cd69`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `9be81ed2f2adbdba912e408f6cd2dcd4b5c08fafb82c5c0b229369fff83b9f3a`
  (`CNTP_CTL_EL0` patched once at `0x4ce348`; 0 occurrences in kernel and payload).
- Payload `out/marble-adsp.payload`: 53,474,928 bytes, SHA-256
  `962b729c429c6fd6833a4a14550c127ef422d5437bac8ad72b6d2abb4054eb69`.
- Firmware blob `out/adsp2.fwblob` (`SWEETFW1`, 31 entries, 35,215,550 bytes): SHA-256
  `efe9ab898c3c825f4df08bb4dce18b62a55a3d110195148c6a6609f5c24b6bdd`.
- Identity: `sweettime=1796276452`, `sweetwifi=3`, 435-byte cmdline (`<= 590`),
  `unentitled_ios_sim_launch=1` once, `marble_touch=0`, `sweettouch=0`,
  `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`, `sweethap=0`, `sweetgpu=0`,
  `cpus=8`.

Changes versus boot79:
1. `sweet_wifi_smmu.c`: accept any idle context bank whose `SCTLR.M == 0`
   (`!(status & 1u)`) rather than `status == 0`, preserving `init_sctlr` match
   checking before register writes (`SW_WIFI_SMMU_CONTEXT`).
2. `sweet_wifi_runtime.c`: log `SWEET WIFI SMMU: bank=%u slot=%u sctlr=%#x
   cbar=%#x cba2r=%#x tcr2=%#x tcr=%#x mair0=%#x smr=%#x s2cr=%#x` on any SMMU
   commit rejection.

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` and again in `fastboot` before booting.
- Read-only HFSX preflight (`+1024` offset in 4KiB block) on `userdata`: verify
  signature `HX` and geometry match prior baseline (`total_blocks=4194304`,
  `allocation_block_size=4096`) without modifying partitions.
- Save a fresh pre-ring before rebooting (`boot79` ended at `total=115569`).
- Post-ring must contain a valid SWEETLOG window with `sweettime=1796276452`.

## Device decision gates

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime=1796276452` and fresh ring witnesses appear. |
| Isolation | `embedded=1 admitted=1`; touch/audio/ADSP/GLINK/GPU disabled; no GPU/GMU activity. |
| Endpoint & MSI | PCIe stage 3 + `map-pcie a=0x60400000 b=0x200000` + `msi-cap a=0x50 b=0x5`. |
| SMMU commit | Either `CB74` passes `SW_WIFI_SMMU_CONTEXT` (`step >= 3`) through `SW_WIFI_SMMU_CONFIGURED` (`step 7`), or `SWEET WIFI SMMU:` captures exact hardware `SCTLR`/`CBAR`/`CBA2R`/`TCR2`/`TCR`/`MAIR0`/`SMR`/`S2CR` readbacks on rejection. |
| DMA / Firmware / MHI (if SMMU succeeds) | `msi-poll-setup`, `bme-enable`, `mhi-start`, `SWEETFW1` firmware fetch, BHI/BHIE transfer witness, `firmware-and-stack-ready` (or exact first post-SMMU fault/errno/milestone). |
| Completion / stability | Record runtime exit errno/milestone and userland/panic observations separately. |
