# Wi-Fi SecureDT kSuccess=1 fix + MHI firmware transfer (#311) / boot83 — pre-boot criteria

2026-12-03, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **83**, budget before attempt **82/120**. Operator explicitly
authorized continuing after `boot82` root-cause report (`继续`). Require expected
research device serial (`2aa26095`) and product `marble`, read-only HFSX preflight,
and fresh pre-ring before sending at most one RAM-only `fastboot boot` via
`scripts/boot_one.sh`. No retry, flash/erase/format/set_active, raw partition
writes, GPU probe, scan, association or DHCP test.

Candidate:
`images/shim-iosroot-adsp.img` (built from GitHub Actions run `47071590638`,
titled `xnu #311 (workflow_dispatch)`, commit `20ca00a` + local
`scripts/fetch_wifi_kernel.sh 47071590638` + `scripts/mkimage.sh`).
- Android boot image: 65,122,304 bytes, SHA-256
  `92b56fad5645bf4315b0550e0930e5cba0aef9d7fcc9c441180ab89597852975`.
- Raw Actions `kernel.wifi`: 18,835,088 bytes, SHA-256
  `ae78557cd5beb5e65cf02138f88b3a5861410e72958f7f3219b80fffbd7bd66b`.
- Patched `out/kernel.wifi.adsp`: 18,835,088 bytes, SHA-256
  `e32fa1e86cd76498bea22d837aa738a1f979031e8781f1e18ae20a4a2b08e6bf`
  (`CNTP_CTL_EL0` patched once at `0x4ce348`; 0 occurrences in kernel and payload).
- Payload `out/marble-adsp.payload`: 53,475,520 bytes, SHA-256
  `6340e7a6149da8d3c850e0796a63221cb0975900b85ac062213b02d456627239`.
- Firmware blob `out/adsp2.fwblob` (`SWEETFW1`, 31 entries, 35,215,550 bytes): SHA-256
  `efe9ab898c3c825f4df08bb4dce18b62a55a3d110195148c6a6609f5c24b6bdd`.
- Identity & runtime defaults: `sweettime=1796289586`, `sweetwifi=3`, `sweetreboot=1`,
  `sweetwififw=3` (auto WCOMB→IO / IOMallocData→IOMallocContiguous), `sweetwifimhi=30` s,
  `sweetwifidrv=4`, `sweetwifireset=15` s, 435-byte cmdline (`<= 590`),
  `unentitled_ios_sim_launch=1` once, `marble_touch=0`, `sweettouch=0`, `sweetadsp=0`,
  `sweetbatt=0`, `sweetglink=0`, `sweethap=0`, `sweetgpu=0`, `cpus=8`.

Change versus boot82:
- `sweet_wifi_firmware.c`: compare `SecureDTLookupEntry()` and `SecureDTGetProperty()`
  against `XNU_DT_SUCCESS` (`1`, matching `pexpert/pexpert/device_tree.h` `kSuccess = 1`)
  instead of `0`.

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` and again in `fastboot` before booting.
- Read-only HFSX preflight (`+1024` offset in 4KiB block on `/dev/block/sda33` at
  `skip=53529600`): verify signature `HX` and geometry match prior baseline
  (`total_blocks=4194304`, `allocation_block_size=4096`) without modifying partitions.
- Save a fresh pre-ring before rebooting (`boot82` ended at `total=56299`).
- Post-ring must contain a valid SWEETLOG window with `sweettime=1796289586`.

## Device decision gates

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime=1796289586` and fresh ring witnesses appear. |
| Isolation | `embedded=1 admitted=1`; touch/audio/ADSP/GLINK/GPU disabled; no GPU/GMU activity. |
| Firmware inventory & borrow | `fw-inv` reports non-zero KiB (`SWEETFW1` scanned at `step=7`, `dt=1/1(16)`), `firmware-borrow` succeeds for WCN6855 blobs (`amss.bin`, `board-2.bin`, `m3.bin`, `regdb.bin`), or exact `FWDIAG`/`FWFAIL` pinpoints next blocker. |
| BHI / MHI & Stack bring-up | Observe `bhi-state` progression, `bhi-transfer`/`bhie-transfer`, `msi-observed`, `firmware-and-stack-ready`, or `SWEET WIFI MHI1/MHI2` & `SWEET WIFI DRV:` diagnostic witness. |
| Auto-reboot & stability | `SWEET WIFI: PSCI SYSTEM_RESET` resets the device cleanly back to Android/TWRP; no kernel panic in window. |
