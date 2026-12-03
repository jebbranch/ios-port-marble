# Wi-Fi resident interface (en0 + IO80211 + kern_ctl + OTA scan, #313) / boot84 — pre-boot criteria

2026-12-03, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **84**, budget before attempt **83/120**. Operator
authorized building `#313` and downloading it for `boot84` resident interface +
initial OTA scan verification (`sweetwifinet=1 sweetwifireside=60`). Require
expected research device serial (`2aa26095`) and product `marble`, read-only
HFSX preflight, and fresh pre-ring before sending at most one RAM-only
`fastboot boot` via `scripts/boot_one.sh`. No retry,
flash/erase/format/set_active, raw partition writes, GPU probe, association, or
DHCP test.

Candidate:
`images/shim-iosroot-adsp.img` (built from GitHub Actions run `47088394286`,
titled `xnu #313 (workflow_dispatch)`, commit `baf483a` + local CNTP patch +
`scripts/mkimage.sh`).
- Android boot image: 65,200,128 bytes, SHA-256
  `7f3e959ce07e2c357566343707baaa035003c7b596bbe9a345284ff76b2d657f`.
- Raw Actions `kernel.wifi`: 18,929,032 bytes, SHA-256
  `3c0e804ada9eb9a5d74e610f7b71c14125d973028dbcd31c8107357a68b2feee`.
- Patched `out/kernel.wifi.adsp`: 18,929,032 bytes, SHA-256
  `34b74c8ceadff6fcf63ff572a0e48311b7a57aab554babd628a49279240a3f3f`
  (`CNTP_CTL_EL0` patched once at `0x4d2348`; 0 occurrences in kernel and payload).
- Payload `out/marble-adsp.payload`: 53,553,088 bytes, SHA-256
  `00f31a83289445e8bd70313a61b525523bd64605dc51c85dfb8736b67e6c0e35`.
- Firmware blob `out/adsp2.fwblob` (`SWEETFW1`, 31 entries, 35,215,550 bytes): SHA-256
  `efe9ab898c3c825f4df08bb4dce18b62a55a3d110195148c6a6609f5c24b6bdd`.
- Identity & runtime defaults: `sweettime=1796296932`, `sweetwifi=3`,
  `sweetwifinet=1`, `sweetwifireside=60`, `sweetwifimhi=30`, `sweetwifidrv=4`,
  `sweetwifireset=15`, `sweetreboot=1`, `unentitled_ios_sim_launch=1` once,
  `marble_touch=0`, `sweettouch=0`, `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`,
  `sweethap=0`, `sweetgpu=0`, `cpus=8`, 518-byte cmdline (`<= 590`).

Change versus boot83:
- `0304-sweet-wifi-net-interface.patch`: XNU built-in `SweetWifiNet` (`en0`
  `ifnet_allocate_extended` + `IFNET_SUBFAMILY_WIFI`, `IONetworkStack` /
  `IO80211Controller` / `IO80211Interface`, `Apple80211` `SIOCGA80211` /
  `SIOCSA80211` ioctl handler, `kev_post_msg` cluster support in `kern_event.c`,
  and `org.unixnu.wifi.control` `kern_ctl` endpoint).
- `sweet_wifi_runtime.c` + `0303`: add `sweetwifinet=1` / `sweetwifireside=60`
  resident loop calling `ctl_start`, `net_start`, `nw_wifi_power(1)`, initial
  `nw_wifi_scan(NULL, 0)`, logging `scan-complete` and `SWEET WIFI AP:` entries,
  and exiting cleanly on `net-reside-done`.

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` and again in `fastboot` before booting.
- Read-only HFSX preflight (`+1024` offset in 4KiB block on `/dev/block/sda33` at
  `skip=53529600`): verify signature `HX` and geometry match prior baseline
  (`total_blocks=4194304`, `allocation_block_size=4096`) without modifying partitions.
- Save a fresh pre-ring before rebooting (`boot83` ended at `total=57276`).
- Post-ring must contain a valid SWEETLOG window with `sweettime=1796296932`.

## Device decision gates

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime=1796296932` and fresh ring witnesses appear. |
| Isolation | `embedded=1 admitted=1`, `cfg ... net=1 reside=60s`; touch/audio/ADSP/GLINK/GPU disabled; no GPU/GMU activity. |
| Stack bring-up | `firmware-and-stack-ready a=0x4` + `net-ctl-ready` + `net-if-up`. |
| Interface & userspace | `SweetWifiNet` attaches (`SWEET MARK: wifi net v1 en0 io80211 ctl`), `en0 is up`, `wifid` / `configd` interact or settle without panic. |
| OTA scan & residency | Observe `net-scan-started`, `scan-complete`, discovered `SWEET WIFI AP:` lines (or exact scan diagnostic), and `net-reside-done` -> `runtime exit errno=0 milestone=5`. |
| Auto-reboot & stability | `SWEET WIFI: PSCI SYSTEM_RESET` resets the device cleanly; no kernel panic or watchdog reset in window. |
