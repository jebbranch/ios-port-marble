# Wi-Fi control transport bind + driver error logs + sweetreboot / boot81 — pre-boot criteria

2026-12-03, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **81**, budget before attempt **80/120**. Operator explicitly
authorized modifying, building `#309`, confirming device identity, and testing
(`可以`). Require expected research device serial (`2aa26095`) and product
`marble`, read-only HFSX preflight, and fresh pre-ring before sending at most one
RAM-only `fastboot boot` via `scripts/boot_one.sh`. No retry, flash/erase/format/
set_active, raw partition writes, GPU probe, scan, association or DHCP test.

Candidate:
`images/shim-iosroot-adsp.img` (built from GitHub Actions run `47047041325`,
titled `xnu #309 (workflow_dispatch)`, commit `ebd2ff3` + local
`scripts/fetch_wifi_kernel.sh 47047041325` + `scripts/mkimage.sh`).
- Android boot image: 65,122,304 bytes, SHA-256
  `05fd992204f8ce32972da295b1d73f758868a84e9c15c6f6193a21940d847b5d`.
- Raw Actions `kernel.wifi`: SHA-256
  `7e9afd282106540687b38b4f27de11b27e82aeb7a333e78ef534dcd518f89e8f`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `bd7cf378fdd4165844a68b082aed1226e7de4709f694e84f77df7cd3c5fe0cb2`
  (`CNTP_CTL_EL0` patched once at `0x4ce348`; 0 occurrences in kernel and payload).
- Payload `out/marble-adsp.payload`: 53,475,088 bytes, SHA-256
  `2e00359a2176812363b53f05eae521de938426319e75516374dc067ac9284f86`.
- Firmware blob `out/adsp2.fwblob` (`SWEETFW1`, 31 entries, 35,215,550 bytes): SHA-256
  `efe9ab898c3c825f4df08bb4dce18b62a55a3d110195148c6a6609f5c24b6bdd`.
- Identity: `sweettime=1796279143`, `sweetwifi=3`, `sweetreboot=1`, 435-byte
  cmdline (`<= 590`), `unentitled_ios_sim_launch=1` once, `marble_touch=0`,
  `sweettouch=0`, `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`, `sweethap=0`,
  `sweetgpu=0`, `cpus=8`.

Changes versus boot80:
1. `sweet_wifi_runtime.c`: call `nw_wifi_control_transport_set()` with diagnostic
   `control_send`/`control_wake` callbacks before `nw_wifi_start()`, resolving
   the `nl80211_init()` → `nw_wifi_control_bind()` `-EBUSY` failure.
2. `sweet_wifi_runtime.c`: `driver_log()` records bounded/sanitized `level <= 4`
   `SWEET WIFI DRV:` messages in SWEETLOG.
3. `0303-sweet-wifi-runtime-boot-hook.patch`: honor `sweetreboot=1` via
   `IOSleep(15000)` + `PSCI SYSTEM_RESET` after `runtime exit` + `sweet_log_sync()`.

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` and again in `fastboot` before booting.
- Read-only HFSX preflight (`+1024` offset in 4KiB block) on `userdata`: verify
  signature `HX` and geometry match prior baseline (`total_blocks=4194304`,
  `allocation_block_size=4096`) without modifying partitions.
- Save a fresh pre-ring before rebooting (`boot80` ended at `total=122234`).
- Post-ring must contain a valid SWEETLOG window with `sweettime=1796279143`.

## Device decision gates

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime=1796279143` and fresh ring witnesses appear. |
| Isolation | `embedded=1 admitted=1`; touch/audio/ADSP/GLINK/GPU disabled; no GPU/GMU activity. |
| Endpoint, MSI & SMMU | Stage-3 PCIe, `msi-cap a=0x50 b=0x5`, `CB74` (`slot=6`) SMMU steps `1,2,3,5,6,7`, `msi-poll-setup`, `bme-enable`, `mhi-start`. |
| Driver start & Firmware DMA | `nw_wifi_start()` advances past stage 0 into `ath11k_pci_init()` (`firmware-borrow`, `bhi-state` EE progression, `bhi-transfer` / `bhie-transfer`, `msi-observed`, `firmware-and-stack-ready`, or exact `SWEET WIFI DRV:` failure witness if stopped). |
| Auto-reboot & stability | `SWEET WIFI: PSCI SYSTEM_RESET` resets the device cleanly back to Android/TWRP; no kernel panic in window. |
