# Wi-Fi in-kernel OTA scan + clean exit fix (#314) / boot85 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `da53291`. Criteria were not edited after boot.

## Decision

**PARTIAL (`errno=0 milestone=5`, clean `PSCI SYSTEM_RESET`, zero panics;
`self-scan` stopped at `rdev-ops.h:463` `NW_CONTROL_INVALID` because `NW_CONTROL_SCAN`
omitted `NW_CONTROL_ATTR_SCAN_SSIDS`).**

1. **Clean residency & exit confirmed**: All `boot84` gains repeated (`en0` MAC
   `00:03:7f:12:15:96`, `102` channels, **145 `Apple80211` `wifid` ioctls**
   during 60s), and removing `nw_wifi_set_events(NULL)` completely eliminated
   the exit panic: `net-reside-done` → `transport-stop a=0 b=0x4` →
   `transport-retained a=0 b=0x6` → `runtime exit errno=0 milestone=5` → clean
   `PSCI SYSTEM_RESET` back into Android (`adb state: device`).
2. **Firmware identity logged (`drv=6`)**: `wcn6855 hw2.1`,
   `chip_id 0x12 chip_family 0xb board_id 0xff soc_id 0x400c1211`,
   `fw_version 0x11088c35`, `fw_build_id WLAN.HSP.1.1-03125-QCAHSPSWPL_V1_V2_SILICONZ_LITE-3.6510.41`.
3. **Why `self-scan-finish a=0x1 b=0` (`scans=0`)**:
   - Line 1075 `SWEET WIFI DRV: 6 wifi: radio on applied`
   - Line 1076 `SWEET WIFI RUNTIME: self-scan-sent a=0x2 b=0`
   - Line 1077 `SWEET WIFI DRV: 4 warning at .../cfg80211/rdev-ops.h:463`
   In `nw_cfg80211_control.c:75-76`, when `NW_CONTROL_ATTR_SCAN_SSIDS` is absent
   (`ssid_bytes == 0`), `request->req.ssids` is set to a non-NULL trailing
   address with `n_ssids == 0`, triggering `WARN_ON_ONCE(!request->req.n_ssids && request->req.ssids)`
   → `-EINVAL` (`NW_CONTROL_INVALID` = `1`). Sending one 33-byte zero wildcard
   SSID in `NW_CONTROL_ATTR_SCAN_SSIDS` resolves this immediately.

Budget after this attempt is **85/120**.

## Execution, preflight, and identity

- ADB preflight (`2aa26095`, `ro.product.device=marble`):
  - `userdata` (`/dev/block/sda33`): `start=24858624`, `size=470183896` sectors.
  - HFSX read-only header at `skip=53529600`:
    `sig=b'HX'`, `ver=5`, `files=196682`, `folders=148250`,
    `blk_sz=4096`, `total_blks=4194304`, `free_blks=734788`;
    4KiB SHA-256 `e118f7434e7f6a20e87ad202f31c45f34c901fc8fa243e529c2210b29b67e100`,
    VH 512B SHA-256 `4a5af71cda9ad9004a2d197491f4f530322e638ea2767b0325103123311c44da`.
  - Pre-ring: `logs/raw/ring-wifi-net-boot85-pre-20261203.bin`
    (`c2f15dca3543780bc9d5f08583127077a3a8e185aaa4c86ff910f135967e82f9`, `4,198,400` bytes),
    `logs/ring-wifi-net-boot85-pre-20261203.txt` (`total=115580`, `seq=74`).
- Fastboot identity & boot:
  - `product: marble`, `max-download-size: 805306368`.
  - `Sending 'boot.img' (63672 KB) OKAY [1.502s]`, `Booting OKAY [0.107s]`.
- Post-boot raw ring: [`../../logs/raw/ring-wifi-net-boot85-20261203.bin`](../../logs/raw/ring-wifi-net-boot85-20261203.bin),
  `4,198,400` bytes, SHA-256 `c93c7f5dc56a5f3c86069cd1437d77b981e3133f8a489dc2ba0c3efc751c7bbf`.
  `SWEETLOG` v1, `total=117933`, `seq=80`.
- Decoded ring: [`../../logs/ring-wifi-net-boot85-20261203.txt`](../../logs/ring-wifi-net-boot85-20261203.txt),
  `117,688` bytes, SHA-256 `3e89017a9e582aaed1619df67fdde0823568b224e408e69afc265f24ea2037a5`.
  Matches `sweettime=1796299153`. Device auto-rebooted cleanly to Android (`adb state: device`).

## Frozen gate assessment

| Gate | Outcome | Evidence |
| --- | --- | --- |
| Identity | Passed | `sweettime=1796299153`, new `total=117933`, `seq=80`. |
| Isolation | Passed | `embedded=1 admitted=1`, `cfg fw=3 mhi=30s drv=6 net=1 reside=60s`. |
| Self-scan control & OTA APs | Failed (`status=1`) | `self-scan-attach a=0x1 b=0`, `self-scan-sent a=0x2 b=0`, `cfg80211/rdev-ops.h:463` `-EINVAL` (`a=0x1`) from missing `NW_CONTROL_ATTR_SCAN_SSIDS`. |
| Interface & residency | Passed | `en0 is up mac=00:03:7f:12:15:96`, 145 `Apple80211` `wifid` ioctls, `net-reside-done`. |
| Clean teardown & auto-reset | Passed | `transport-stop a=0 b=0x4`, `transport-retained a=0 b=0x6`, `runtime exit errno=0 milestone=5`, `PSCI SYSTEM_RESET`. |
