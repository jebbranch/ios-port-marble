# Wi-Fi station daemon start path, attempt 99 (#331) — pre-boot criteria

2026-12-05. Frozen before the boot; results go to `result.md`.

## Starting point

Attempt 98 staged the daemon (`SWEET WPA: installer binary=0 job=0 … staged=1`)
but launchd never ran it: this OS delivers its entire job table through one
signed cache that `launchd_cache_loader` validates during early boot, and
`/System/Library/LaunchDaemons` is not read at all. With the kernel responder
yielding, the port stayed empty and Settings listed no hotspots. See
[`../wifi-join-boot98-plan/result.md`](../wifi-join-boot98-plan/result.md).

## Scope and candidate

Planned total attempt **99**, budget before attempt **98/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring. No flash/erase, no GPU probe.

Candidate: `images/shim-iosroot-adsp.img` from the `xnu #331` run plus a local
`CNTP_CTL_EL0` patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`; hashes and
marker grep appended here before the boot.

Change versus attempt 98:
- the payload gains a second image, `nw_station_shim_ios.bin`: it detaches a
  supervisor (double fork + setsid) that re-execs `/usr/libexec/sweetwpa` every
  3 s until the kernel control port exists, then execs the real loader with the
  same argv.
- `0308` installs that shim **in place of** every existing
  `launchd_cache_loader` candidate, after copying the original to
  `<path>.real` and refusing to replace anything without that backup.
- `sweetwpa=0` restores `<path>.real` over the loader and stages nothing.

Local gates: `tools/test_wifi_wpa_service_host.py` 5 checks (both payloads,
entry points, job plist); `tools/test_wifi_join_host.py` 14 scenarios;
`clang -mkernel -Werror` on both adapters; `0308` applies cleanly and reproduces
its target byte-for-byte.

## Decision gates

| Gate | Evidence |
| --- | --- |
| Identity | `sweettime` matches; fresh ring window. |
| Staging | `SWEET WPA: installer binary=0 job=0 … staged=1`. |
| Shim placed | `SWEET WPA: shim backup=0 …` then `SWEET WPA: shim installed=0 bytes=68608 path=/usr/libexec/launchd_cache_loader`. |
| Boot unchanged | the boot task still runs: `exec launchd_cache_loader`, `Sending validated cache to launchd`, `Cache sent to launchd successfully`, and SpringBoard comes up. |
| Daemon started | an `exec sweetwpa` (or the daemon's own syslog lines) appears after the radio is up, without any operator action. |
| Scans answered | Settings lists hotspots again, with no `self-scan-attach` in the ring (the daemon owns the port). |
| Open network | joins end to end: `join finished: result=0`, DHCP lease. |
| WPA2 | password hotspot: `WPA: Key negotiation completed`, `result=0`, DHCP lease. |
| Stability | No panic; no `SWEET Wi-Fi shim reported a fatal error`. |

## Recovery

If the shim cannot exec (code signing policy) or the loader path is wrong, the
boot task fails but the disk state is recoverable: boot with `sweetwpa=0`, which
restores `<path>.real` before launchd starts. Every path the installer touches is
logged.

## Explicit non-claims

No throughput, roaming, PMF/SAE or 6 GHz claim. This round is about the start
path only.
