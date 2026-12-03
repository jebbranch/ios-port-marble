# Wi-Fi in-kernel OTA scan + clean exit fix (#314) / boot85 — pre-boot criteria

2026-12-03, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **85**, budget before attempt **84/120**. Operator
authorized testing `#314` (`done` after reporting `boot84` fix & `#314` queue).
Require expected research device serial (`2aa26095`) and product `marble`,
read-only HFSX preflight, and fresh pre-ring before sending at most one RAM-only
`fastboot boot`. No retry, flash/erase/format/set_active, raw partition writes,
GPU probe, association, or DHCP test.

Candidate:
`images/shim-iosroot-adsp.img` (built from GitHub Actions run `47097699341`,
titled `xnu #314 (workflow_dispatch)`, commit `c3d5cb9` + local CNTP patch +
`scripts/mkimage.sh`).
- Android boot image: 65,200,128 bytes, SHA-256
  `039cbe54a87bb19eb99a9cbed163c919625c54b00980d570f55fe52955ad6710`.
- Raw Actions `kernel.wifi`: 18,929,424 bytes, SHA-256
  `3ebc3dd668cfa5ab3fd02185fbb1168ba0460346517a12f8d226e2b25f86a9fc`.
- Patched `out/kernel.wifi.adsp`: 18,929,424 bytes, SHA-256
  `81b422c3364fc0c88c6b4b0d0377f87d76119214d3d9ec997236e5096ac2706d`
  (`CNTP_CTL_EL0` patched once at `0x4d2348`; 0 occurrences in kernel and payload).
- Payload `out/marble-adsp.payload`: 53,553,472 bytes, SHA-256
  `81c8935d9ba58aedbb3b8b332870713e83c73eaa7b0833a8c0f7903f62e3307c`.
- Firmware blob `out/adsp2.fwblob` (`SWEETFW1`, 31 entries, 35,215,550 bytes): SHA-256
  `efe9ab898c3c825f4df08bb4dce18b62a55a3d110195148c6a6609f5c24b6bdd`.
- Identity & runtime defaults: `sweettime=1796299153`, `sweetwifi=3`,
  `sweetwifinet=1`, `sweetwifireside=60`, `sweetwifimhi=30`, `sweetwifidrv=6`,
  `sweetwifireset=15`, `sweetreboot=1`, `unentitled_ios_sim_launch=1` once,
  `marble_touch=0`, `sweettouch=0`, `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`,
  `sweethap=0`, `sweetgpu=0`, `cpus=8`, 518-byte cmdline (`<= 590`).

Change versus boot84:
- `sweet_wifi_runtime.c`: never pass `NULL` to `nw_wifi_set_events()`; perform
  a temporary in-kernel `NW_CONTROL_INFO` → `NW_CONTROL_SCAN` control exchange
  on `self_scan_sess` at `net-if-up`, log discovered APs (`SWEET WIFI AP:`),
  and detach once `NW_CONTROL_SCAN_DONE` finishes (`<= 15s`).

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` and again in `fastboot` before booting.
- Read-only HFSX preflight (`+1024` offset in 4KiB block on `/dev/block/sda33` at
  `skip=53529600`): verify signature `HX` and geometry match prior baseline
  (`total_blocks=4194304`, `allocation_block_size=4096`) without modifying partitions.
- Save a fresh pre-ring before rebooting (`boot84` ended at `total=115580`).
- Post-ring must contain a valid SWEETLOG window with `sweettime=1796299153`.

## Device decision gates

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime=1796299153` and fresh ring witnesses appear. |
| Isolation | `embedded=1 admitted=1`, `cfg ... drv=6 net=1 reside=60s`; GPU/ADSP/GLINK disabled. |
| Self-scan control & OTA APs | Observe `self-scan-attach`, `self-scan-sent`, `scan-complete a=0x1` (`scans >= 1`), `SWEET WIFI AP:` entries (`bss > 0`), and `self-scan-finish`. |
| Interface & residency | `en0 is up`, `wifid` `Apple80211` interaction continues without panic, `net-reside-done`. |
| Clean teardown & auto-reset | `transport-stop a=0 b=0x4`, `transport-retained a=0`, `runtime exit errno=0 milestone=5`, and clean `PSCI SYSTEM_RESET` (no exit NULL-deref panic). |
