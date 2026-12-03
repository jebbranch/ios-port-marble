# Wi-Fi resident interface (`en0` + `IO80211` + `kern_ctl`, `#313`) / boot84 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `61685de`. Criteria were not edited after boot.

## Decision

**PARTIAL / EXIT PANIC (`en0` + `IO80211` + `kern_ctl` + 133 `wifid` ioctls live;
`scans=0` + `_nw_wifi_set_events(NULL)` exit panic).**

1. **Interface & userspace live**: `SweetWifiNet` attached (`SWEET MARK: wifi net
   v1 en0 io80211 ctl`), `org.unixnu.wifi.control` registered (`net-ctl-ready`),
   `ath11k` reached `stage=4`, `en0` attached with real firmware MAC
   `00:03:7f:12:6c:51` (`102` channels, `net-if-up a=0x6c51 b=0x66`), `IONetworkStack`
   opened `en0`, and iOS `wifid` issued **133 `Apple80211` ioctls** (`req 1..133`,
   including `type 12`, `16`, `17`, `19`, `103`, `254`) across the full 60s window
   with zero panics.
2. **Why `scans=0` (`net-reside-done a=0 b=0`)**: In `nw_mainline.c`, `nw_wifi_scan()`
   only emits an `NW_CONTROL_SCAN_REQUEST` event over `org.unixnu.wifi.control`
   and waits for an attached supplicant client to send `NW_CONTROL_SCAN`. With no
   userspace `unixnu-wpa_supplicant` staged yet in HFS+, no `NW_CONTROL_SCAN`
   command arrived to invoke `cfg80211_scan()`.
3. **Why exit panicked (`pc=0xfffffe0007b0d528`, `lr=0xfffffe0007bf819b`)**:
   On exit after `net-reside-done`, `sweet_wifi_runtime.c` called
   `net_set_events_op(NULL)`, which passed `NULL` (`x0=0`) to `_nw_wifi_set_events`,
   which unconditionally loads `[x0]` (`ldp x8, x9, [x0]` at `_nw_wifi_set_events + 0x0`).

Budget after this attempt is **84/120**.

## Execution, preflight, and identity

- ADB preflight (`2aa26095`, `ro.product.device=marble`):
  - `userdata` (`/dev/block/sda33`): `start=24858624`, `size=470183896` sectors.
  - HFSX read-only header at `skip=53529600` (`+1024` byte offset):
    `sig=b'HX'`, `ver=5`, `files=196651`, `folders=148233`,
    `blk_sz=4096`, `total_blks=4194304`, `free_blks=756329`;
    4KiB SHA-256 `f589c252b9ad195bf421e4718649959b7155361b4749c5e077117e90e2005f62`,
    VH 512B SHA-256 `cd09186028905c034bd94de560c3a8b4d5b3b60928f24f55e14878674251e08b`.
  - Pre-ring: `logs/raw/ring-wifi-net-boot84-pre-20261203.bin`
    (`9bf45ce74ba1a15489deb8b46b660cdc4871540345a6b79385973bfd75e188de`, `4,198,400` bytes),
    `logs/ring-wifi-net-boot84-pre-20261203.txt` (`total=57276`, `seq=42`).
- Fastboot identity & boot:
  - `product: marble`, `max-download-size: 805306368`.
  - `Sending 'boot.img' (63672 KB) OKAY [1.509s]`, `Booting OKAY [0.106s]`.
- Post-boot raw ring: [`../../logs/raw/ring-wifi-net-boot84-20261203.bin`](../../logs/raw/ring-wifi-net-boot84-20261203.bin),
  `4,198,400` bytes, SHA-256 `c2f15dca3543780bc9d5f08583127077a3a8e185aaa4c86ff910f135967e82f9`.
  `SWEETLOG` v1, `total=115580`, `seq=74`.
- Decoded ring: [`../../logs/ring-wifi-net-boot84-20261203.txt`](../../logs/ring-wifi-net-boot84-20261203.txt),
  `115,580` bytes, SHA-256 `8fd2dd9712e0ff13d5e2b6a38a627e1954b0b085b36204f4069a035b32cc26`.
  Matches `sweettime=1796296932`. Device returned in `recovery` (`adb state: recovery`).

## Frozen gate assessment

| Gate | Outcome | Evidence |
| --- | --- | --- |
| Identity | Passed | `sweettime=1796296932`, new `total=115580`, `seq=74`. |
| Isolation | Passed | `embedded=1 admitted=1`, `cfg fw=3 mhi=30s drv=4 net=1 reside=60s`; GPU/ADSP/GLINK disabled. |
| Stack bring-up | Passed | `net-ctl-ready a=0x3c b=0`, `firmware-and-stack-ready a=0x4 b=0x2c`, `net-if-up a=0x6c51 b=0x66`. |
| Interface & userspace | Passed | `SWEET MARK: wifi net v1 en0 io80211 ctl`, `SWEET WIFI NET: en0 is up mac=00:03:7f:12:6c:51`, `wifid` issued 133 `Apple80211` requests (`req 1..133`) cleanly. |
| OTA scan & residency | Failed (`scans=0`) | `net-reside-done a=0 b=0`; no control client attached to translate `NW_CONTROL_SCAN_REQUEST` into `NW_CONTROL_SCAN`. |
| Auto-reboot & stability | Failed (exit panic) | Teardown `net_set_events_op(NULL)` dereferenced `NULL` in `_nw_wifi_set_events + 0x0` (`pc=0xfffffe0007b0d528`, `lr=0xfffffe0007bf819b`); no panic during the 60s residency itself. |

## Next fix (`sweet_wifi_runtime.c` -> `#314` / `boot85`)

1. Never pass `NULL` to `nw_wifi_set_events`: `if (ev) nw_wifi_set_events(&nw_ev);` (`net_host_events = NULL` disables event delivery safely).
2. Perform a self-contained in-kernel `NW_CONTROL_INFO` + `NW_CONTROL_SCAN` exchange on `self_scan_sess` at `net-if-up`, log `scan-complete` + `SWEET WIFI AP:` entries, and detach once `NW_CONTROL_SCAN_DONE` completes (`<= 15s`) so `org.unixnu.wifi.control` stays free for `unixnu-wpa_supplicant`.
