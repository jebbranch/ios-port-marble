# Station daemon start path, attempt 102 (#335) — pre-boot criteria

2026-12-05. Frozen before the boot; results go to `result.md`.

## Starting point

Attempt 101 got the whole chain to run for the first time: the shim was accepted
(the signing identity was the missing piece), it exec'd the real loader, and the
daemon was started. Two faults then failed the boot task:

- `abort: launchd port not valid` in the loader, after the boot task had forked
  (`0 Found valid port: 0 Valid: 0` in all three candidates, vs `port 7939
  Valid: 1` on attempt 98) → `SIGABRT` → `Boot task failed` → panic;
- the daemon printed its usage: `wpa_supplicant` needs `-c <config file>`.

## Scope and candidate

Planned total attempt **102**, budget before attempt **101/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring.

Candidate: `images/shim-iosroot-adsp.img` from run `47514260895` titled
`xnu #335 (workflow_dispatch)`, commit `2b5c306`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 66,056,192 bytes, SHA-256
  `30731bcb1ee5099e33590c097b191731c713432f30db9e83c0ccc2323eac47ed`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `cac33ae8708c1290d3f96ec45efdc283f2561021c83ffe1a9c2ef4152d424524`
  (`CNTP_CTL_EL0` once at `0x59e348`; 0 in kernel and image).
- Identity `sweettime=1796470712`; `cpus=8`, KEEPALIVE, `sweetwifi=3
  sweetwifitouch=1 sweetwifinet=1 sweetwifireside=0 sweetwifimhi=30
  sweetwifidrv=6`, `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`, `sweetgpu=0`.
- Payloads: daemon 0xbe120 = 778,528 B; shim `0x10d60` = 68,960 B, signed as
  `com.apple.launchd_cache_loader`; `sweetwpa.conf` appears twice (config text
  and the path).
- Installer marker: `SWEET WPA: installer binary=%d job=%d config=%d bytes=%u
  staged=%d`.

Change versus attempt 101:
- the supervisor is started with `posix_spawn` instead of `fork`, so the boot
  task's launchd port survives and the loader it execs afterwards still finds it;
- `/usr/libexec/sweetwpa.conf` is written and passed with `-c`.

Local gates: `tools/check_xnu_api.py` 0 problems; `tools/test_wifi_wpa_service_host.py`
5 checks; `tools/test_wifi_join_host.py` 14 scenarios; `0308` applies cleanly and
reproduces its target byte-for-byte.

## Decision gates

| Gate | Evidence |
| --- | --- |
| Staging | `SWEET WPA: shim backup=…`, `shim installed=0 …`, `installer … config=0 … staged=1`. |
| Loader survives | `exec launchd_cache_loader` → `exec launchd_cache_loader.real` → `Found valid port: <n> Valid: 1` → `Cache sent to launchd successfully`; no `abort`/`SIGABRT`. |
| Boot completes | SpringBoard up. |
| Daemon runs | `exec sweetwpa` with no usage text; `wlan0:` driver lines follow. |
| Scans answered | Settings lists hotspots, no `self-scan-attach`. |
| Open network | `join finished: result=0` + DHCP. |
| WPA2 | `WPA: Key negotiation completed`, `result=0`, DHCP. |
| Stability | No panic. |

## Recovery

`sweetwpa=0` restores `<path>.real` over the loader before launchd starts
(proven on attempt 100).

## Explicit non-claims

No throughput, roaming, PMF/SAE or 6 GHz claim.
