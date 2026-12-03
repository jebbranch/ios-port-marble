# Wi-Fi boot-arg firmware/MHI/reset/log diagnostics (#310) / boot82 — pre-boot criteria

2026-12-03, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **82**, budget before attempt **81/120**. Operator authorized
multi-mode boot-arg testing (`为什么不试试把多次尝试结合在一起然后用不同的启动参数指定呢？`
and `继续`). Require expected research device serial (`2aa26095`) and product
`marble`, read-only HFSX preflight, and fresh pre-ring before sending at most one
RAM-only `fastboot boot` via `scripts/boot_one.sh`. No retry, flash/erase/format/
set_active, raw partition writes, GPU probe, scan, association or DHCP test.

Candidate:
`images/shim-iosroot-adsp.img` (built from GitHub Actions run `47065825241`,
titled `xnu #310 (workflow_dispatch)`, commit `8a40fd5` + local
`scripts/fetch_wifi_kernel.sh 47065825241` + `scripts/mkimage.sh`).
- Android boot image: 65,122,304 bytes, SHA-256
  `bbe5a2f79e56cf10b6813ed8535235e884976f1e7df9c68b917fac03705f4f73`.
- Raw Actions `kernel.wifi`: 18,835,088 bytes, SHA-256
  `64e50d1cd02cba6a2e2419695222be9e56c330577e6255b297ceadcd902a75e1`.
- Patched `out/kernel.wifi.adsp`: 18,835,088 bytes, SHA-256
  `44c5f5a849fc562f2a45ab5637de9eacf0eb4bd73935b36c671a86144b72936e`
  (`CNTP_CTL_EL0` patched once at `0x4ce348`; 0 occurrences in kernel and payload).
- Payload `out/marble-adsp.payload`: 53,475,520 bytes, SHA-256
  `c4f21e2857f2a1ae33e38f4004e60e4be0647b35884108a8d1e61ff3b1ab4b2f` (`SWEETFW1` present).
- Firmware blob `out/adsp2.fwblob` (`SWEETFW1`, 31 entries, 35,215,550 bytes): SHA-256
  `efe9ab898c3c825f4df08bb4dce18b62a55a3d110195148c6a6609f5c24b6bdd`.
- Identity & defaults: `sweettime=1796287283`, `sweetwifi=3`, `sweetreboot=1`,
  default runtime config (`sweetwififw=3` auto WCOMB→IO / IOMallocData→IOMallocContiguous,
  `sweetwifimhi=30` s, `sweetwifidrv=4`, `sweetwifireset=15` s), 435-byte cmdline (`<= 590`),
  `unentitled_ios_sim_launch=1` once, `marble_touch=0`, `sweettouch=0`, `sweetadsp=0`,
  `sweetbatt=0`, `sweetglink=0`, `sweethap=0`, `sweetgpu=0`, `cpus=8`.

Changes versus boot81:
1. `sweet_wifi_firmware.{h,c}`: add `sweet_wifi_firmware_set_mode()` (`0`=WCOMB+Data,
   `1`=IO+Data, `2`=IO+Contiguous, `3`=Auto fallback WCOMB→IO & Data→Contiguous) and
   `sweet_wifi_firmware_diag()` capturing DT lookup/prop, `wimg_used`, `blob_pa`/`blob_size`,
   `SWEETFW1` header, `step`, `scan_err`, `last_rc`, and `alloc_contig`.
2. `sweet_wifi_runtime.c`: add `sweet_wifi_runtime_configure()`, log `fw-inv`,
   `SWEET WIFI FWDIAG:` (`pre`, `start-fail`, `loop-exit`), `SWEET WIFI FWFAIL:`, and
   `SWEET WIFI MHI1/MHI2:` (`PCI_COMMAND`, `MSI_EN/STATUS`, `MHICTRL/MHISTATUS`, BHI regs)
   on start failure or timeout.
3. `0303-sweet-wifi-runtime-boot-hook.patch`: parse `sweetwififw`, `sweetwifimhi`,
   `sweetwifidrv`, `sweetwifireset` from boot-args, emit `SWEET WIFI: cfg fw=... mhi=... drv=...`,
   and pass to `sweet_wifi_runtime_configure()` / `PSCI SYSTEM_RESET` grace delay.

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` and again in `fastboot` before booting.
- Read-only HFSX preflight (`+1024` offset in 4KiB block on `/dev/block/sda33` at
  `skip=53529600`): verify signature `HX` and geometry match prior baseline
  (`total_blocks=4194304`, `allocation_block_size=4096`) without modifying partitions.
- Save a fresh pre-ring before rebooting (`boot81` ended at `total=55566`).
- Post-ring must contain a valid SWEETLOG window with `sweettime=1796287283`.

## Device decision gates

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime=1796287283` and fresh ring witnesses appear. |
| Isolation | `embedded=1 admitted=1`; touch/audio/ADSP/GLINK/GPU disabled; no GPU/GMU activity. |
| Config & Inventory | `SWEET WIFI: cfg fw=3 mhi=30 drv=4`, `fw-inv`, and `SWEET WIFI FWDIAG: pre ...` appear. |
| Firmware borrow & MHI | `sweet_wifi_firmware_get()` resolves/explains `boot81` `-2`: either `firmware-borrow` succeeds (`amss.bin`, `board-2.bin`, `m3.bin`, `regdb.bin`) advancing into BHI/BHIe transfer / `msi-observed` / `firmware-and-stack-ready`, or `SWEET WIFI FWDIAG`/`FWFAIL`/`MHI1`/`MHI2` captures the exact root cause. |
| Auto-reboot & stability | `SWEET WIFI: PSCI SYSTEM_RESET` resets the device cleanly back to Android/TWRP; no kernel panic in window. |
