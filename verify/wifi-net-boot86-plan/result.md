# Wi-Fi wildcard SCAN_SSIDS in-kernel OTA scan (#315) / boot86 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `0abdedb`. Criteria were not edited after boot.

## Decision

**PARTIAL — REAL OVER-THE-AIR AP SCAN SUCCEEDED (`scan-complete a=0x1 b=0x1`,
`SWEET WIFI AP: 2e:bb:ac:af:cb:07 ch=6 rssi=-23 ssid=CMCC-EDU`), then hit
`SWEET Wi-Fi shim reported a fatal error` immediately after `self-scan-finish`
called `nw_wifi_control_detach()` + `nw_wifi_power(1)` (`dev_close`/`dev_open`).**

1. **First real over-the-air AP discovered**: Adding `NW_CONTROL_ATTR_SCAN_SSIDS`
   to `NW_CONTROL_SCAN` drove full RF hardware scanning on QCA6490/WCN6855:
   - Line 952 `SWEET WIFI NET: en0 is up mac=00:03:7f:12:9a:f2 caps=0`
   - Line 954 `SWEET WIFI RUNTIME: self-scan-attach a=0x1 b=0`
   - Line 970 `SWEET WIFI RUNTIME: self-scan-sent a=0x2 b=0`
   - Line 1227 `SWEET WIFI RUNTIME: self-scan-finish a=0 b=0x1` (`status=0`, `scans=1`)
   - Line 1228 `SWEET WIFI RUNTIME: scan-complete a=0x1 b=0x1`
   - Line 1229 `SWEET WIFI AP: 2e:bb:ac:af:cb:07 ch=6 rssi=-23 ssid=CMCC-EDU`
2. **Exit/post-scan fatal**: Immediately after line 1229, `halt()` panicked with
   `SWEET Wi-Fi shim reported a fatal error` (`preemption` disabled prevents storage
   sync of the final `lx_bug` line, so the exact `bug at <file>:<line>` string
   needs to be embedded directly in `panic(...)`, and we should not slam
   `nw_wifi_control_detach()` + `nw_wifi_power(1)` right after scan completion).
   Device rebooted back into `recovery`.

Budget after this attempt is **86/120**.

## Execution, preflight, and identity

- ADB preflight (`2aa26095`, `ro.product.device=marble`):
  - `userdata` (`/dev/block/sda33`): `start=24858624`, `size=470183896` sectors.
  - HFSX read-only header at `skip=53529600`:
    `sig=b'HX'`, `ver=5`, `files=196700`, `folders=148249`,
    `blk_sz=4096`, `total_blks=4194304`, `free_blks=731544`;
    4KiB SHA-256 `7c867e76379cda51e9eab5147152883b95531ac50799c29d44479ed1914135f9`,
    VH 512B SHA-256 `6801ab57c8d175d4e135b3dcf3af76deb1b4c060e5a8cbf01d59664500544b63`.
  - Pre-ring: `logs/raw/ring-wifi-net-boot86-pre-20261203.bin` (`4,198,400` bytes),
    `logs/ring-wifi-net-boot86-pre-20261203.txt` (`total=117933`, `seq=80`).
- Fastboot identity & boot:
  - `product: marble`, `max-download-size: 805306368`.
  - `Sending 'boot.img' (63672 KB) OKAY [1.501s]`, `Booting OKAY [0.107s]`.
- Post-boot raw ring: [`../../logs/raw/ring-wifi-net-boot86-20261203.bin`](../../logs/raw/ring-wifi-net-boot86-20261203.bin),
  `4,198,400` bytes, SHA-256 `1e5e34c1311abce0b2303573c9ad27514e441457f30a01d45e0f798e090cef59`.
  `SWEETLOG` v1, `total=56227`, `seq=40`.
- Decoded ring: [`../../logs/ring-wifi-net-boot86-20261203.txt`](../../logs/ring-wifi-net-boot86-20261203.txt),
  `55,982` bytes, SHA-256 `0f062688b534130d85f1101aa20d7b0b82dcbdfea4336c095277293ba14c7277`.
  Matches `sweettime=1796302400`. Device returned in `recovery` (`adb state: recovery`).

## Frozen gate assessment

| Gate | Outcome | Evidence |
| --- | --- | --- |
| Identity | Passed | `sweettime=1796302400`, `total=56227`, `seq=40`. |
| Isolation | Passed | `embedded=1 admitted=1`, `cfg fw=3 mhi=30s drv=6 net=1 reside=60s`. |
| OTA scan & AP discovery | Passed | `self-scan-sent a=0x2 b=0`, `self-scan-finish a=0 b=0x1`, `scan-complete a=0x1 b=0x1`, `SWEET WIFI AP: 2e:bb:ac:af:cb:07 ch=6 rssi=-23 ssid=CMCC-EDU`. |
| Interface & residency | Interrupted | `en0 is up mac=00:03:7f:12:9a:f2` + initial `wifid` ioctls ran; interrupted immediately after `self-scan-finish` `detach`/`power(1)`. |
| Clean teardown & auto-reset | Failed (`driver-fatal`) | `halt()` panicked (`SWEET Wi-Fi shim reported a fatal error`). |
