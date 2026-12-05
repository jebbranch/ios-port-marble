# Wi-Fi join + station daemon staging, attempt 98 (#329) — pre-boot criteria

2026-12-05. Frozen before the boot; results go to `result.md`.

## Starting point

Attempt 97 refused five joins with `NOT_FOUND`: the scan flush added in #326
dropped the BSS the UI was still listing (see
[`../wifi-join-boot97-plan/result.md`](../wifi-join-boot97-plan/result.md)).
The deauth path is confirmed working, and the 0307 request trace captured the
unassociated UI sequence.

Attempts 95 and 96 proved the other half: an open network joins end to end
(`self-join-up`, DHCP lease, ARP answered both ways), while Settings kept
spinning because the UI hand-off (`kCurrentNetwork`) was answered from a BSS
entry that had aged out.

This round changes who owns the join. A pre-shared key needs the four-way
handshake, which the kernel responder cannot do, and the control port accepts
one client at a time. The vendored station daemon is now embedded in the kernel
bundle and staged into the iOS root at boot, before launchd enumerates its jobs.

## Scope and candidate

Planned total attempt **98**, budget before attempt **97/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring. No flash/erase, no GPU probe.

Candidate: `images/shim-iosroot-adsp.img` from the `xnu #329` run (commit
`019944e`, run id recorded in `result.md`) plus a local `CNTP_CTL_EL0` patch and
`KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`; hashes and marker grep appended here
before the boot.

Changes versus attempt 97:
- `scan()` no longer sets `NL80211_SCAN_FLAG_FLUSH`; a join that cannot resolve
  its BSSID asks for one scan on the control channel, waits up to 3 s, resolves
  again, and only then reports `NOT_FOUND` (`self-join-scan`).
- `0308` writes `/usr/libexec/sweetwpa` and
  `/System/Library/LaunchDaemons/org.sweet.sweetwpa.plist` from
  `sweet_patch_ios_cache()`; `sweetwpa=0` disables it.
- once staged, the kernel responder yields the control port: joins and the
  deauth after a disconnect belong to the daemon (`self-scan-yield`).

Local gates: `tools/test_wifi_join_host.py` 14 scenarios;
`tools/test_wifi_wpa_service_host.py` 5 checks (payload bytes, entry points,
job plist); `clang -mkernel -Werror` on both adapters; `0308` applies cleanly and
reproduces its target byte-for-byte.

## Decision gates

| Gate | Evidence |
| --- | --- |
| Identity | `sweettime` matches; fresh ring window. |
| Staging | `SWEET WPA: installer binary=0 job=0 bytes=778528 staged=1` in the ring. Any non-zero error names the file that failed. |
| Job seen | launchd starts the daemon in this same boot: its own syslog lines (driver probe, control port connect) or `self-scan-yield` preceding them. |
| Port handover | `self-scan-yield` once, and no `self-scan-attach` afterwards. |
| Open network | still joins: `self-join-auth → assoc → port → up` is now the daemon's, so expect `wlan0: authenticated` / `associated` and `join finished: result=0` with DHCP. |
| WPA2 | the operator's hotspot with a password: `wlan0: Trying to associate`, `WPA: Key negotiation completed`, `join finished: result=0`, DHCP lease. |
| UI | Settings settles on the connected network (checkmark); `kCurrentNetwork` answers 0 with a result, or the 0307 fallback fires. |
| Stability | No panic; no `SWEET Wi-Fi shim reported a fatal error`. |

## Explicit non-claims

No throughput, roaming, PMF/SAE or 6 GHz claim. If launchd does not pick the job
up in this boot, the fallback is the following boot with the files already on
disk; the ring says which case we are in.
