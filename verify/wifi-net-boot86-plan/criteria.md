# Wi-Fi wildcard SCAN_SSIDS in-kernel OTA scan (#315) / boot86 — pre-boot criteria

2026-12-03, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **86**, budget before attempt **85/120**. Operator
explicitly instructed downloading `#315`, patching, and running `fastboot boot`
without waiting for log pull in this session (`下载下来patch之后直接启动不需要抓日志，
等下一个5h limit刷新后再说`). Post-boot `SWEETLOG` analysis will happen on
next turn after the 5h limit resets (`pull_logs.sh` after the bounded 60s+15s
auto-reset). No retry, flash/erase/format/set_active, raw partition writes,
GPU probe, association, or DHCP test.

Candidate:
`images/shim-iosroot-adsp.img` (built from GitHub Actions run `47102273194`,
titled `xnu #315 (workflow_dispatch)`, commit `a8336de` + local CNTP patch +
`scripts/mkimage.sh`).
- Android boot image: 65,200,128 bytes, SHA-256
  `19b7b380ccabdd71507af4e309fbc41676b7918b01205c1782a2db6b051798f2`.
- Raw Actions `kernel.wifi`: 18,929,424 bytes, SHA-256
  `f43513bb33e9374cf4c58f2f6018c54b6f6be9f8a52288f6a677c2727816584a`.
- Patched `out/kernel.wifi.adsp`: 18,929,424 bytes, SHA-256
  `129fda61383650a7906eaf3af6a7a53416bef120074a315299ff3787e46018f4`
  (`CNTP_CTL_EL0` patched once at `0x4d2348`; 0 occurrences in kernel and payload).
- Payload `out/marble-adsp.payload`: 53,553,472 bytes, SHA-256
  `4ad90af78589025d1bb3198931b830843a3cd501e37ea642666038d63c5003f2`.
- Firmware blob `out/adsp2.fwblob` (`SWEETFW1`, 31 entries, 35,215,550 bytes): SHA-256
  `efe9ab898c3c825f4df08bb4dce18b62a55a3d110195148c6a6609f5c24b6bdd`.
- Identity & runtime defaults: `sweettime=1796302400`, `sweetwifi=3`,
  `sweetwifinet=1`, `sweetwifireside=60`, `sweetwifimhi=30`, `sweetwifidrv=6`,
  `sweetwifireset=15`, `sweetreboot=1`, `unentitled_ios_sim_launch=1` once,
  `marble_touch=0`, `sweettouch=0`, `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`,
  `sweethap=0`, `sweetgpu=0`, `cpus=8`, 518-byte cmdline (`<= 590`).

Change versus boot85:
- `sweet_wifi_runtime.c`: attach `NW_CONTROL_ATTR_SCAN_SSIDS` (33-byte
  wildcard SSID record) to `NW_CONTROL_SCAN` and extend `self_scan_deadline`
  to 25s.

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` and again in `fastboot` before booting.
- Read-only HFSX preflight (`+1024` offset in 4KiB block on `/dev/block/sda33` at
  `skip=53529600`): verify signature `HX` and geometry match prior baseline
  (`total_blocks=4194304`, `allocation_block_size=4096`) without modifying partitions.
- Save a fresh pre-ring before rebooting (`boot85` ended at `total=117933`).
- Deferred post-ring inspection must match `sweettime=1796302400`.

## Device decision gates (to be evaluated on next turn)

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime=1796302400` and fresh ring witnesses appear. |
| Isolation | `embedded=1 admitted=1`, `cfg fw=3 mhi=30s drv=6 net=1 reside=60s`; GPU/ADSP/GLINK disabled. |
| OTA scan & AP discovery | Observe `self-scan-sent`, `scan-complete a=0x1` (`scans >= 1`), `SWEET WIFI AP:` entries (`bss > 0`), and `self-scan-finish a=0`. |
| Interface & residency | `en0 is up`, `wifid` `Apple80211` interaction continues without panic, `net-reside-done`. |
| Clean teardown & auto-reset | `runtime exit errno=0 milestone=5`, clean `PSCI SYSTEM_RESET`. |
