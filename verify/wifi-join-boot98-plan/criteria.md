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

Candidate: `images/shim-iosroot-adsp.img` from run `47503307865` titled
`xnu #330 (workflow_dispatch)`, commit `3422035`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 65,990,656 bytes, SHA-256
  `9337ac135677483ce720475a4c8ca6f5a73c6a5154f2563cfbd68ceda633299c`.
- Patched `out/kernel.wifi.adsp`: 19,718,120 bytes, SHA-256
  `bc89306aa8682c6c4c1edcf7480dd32fcccebfe0650951e39a4c8d4bbfcbfc4b`
  (`CNTP_CTL_EL0` once at `0x58e348`; 0 in kernel and image).
- Identity `sweettime=1796463336`; `cpus=8`, `KEEPALIVE=1` (no `sweetreboot`),
  `sweetwifi=3 sweetwifitouch=1 sweetwifinet=1 sweetwifireside=0 sweetwifimhi=30
  sweetwifidrv=6`, `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`, `sweetgpu=0`.
- Payload: `_nw_supplicant_image` .. `_nw_supplicant_image_end` spans 0xbe120 =
  **778,528 bytes**, exactly the signed daemon image.
- Grep, each exactly once: `SWEET WPA: installer binary=%d job=%d bytes=%u
  staged=%d`, `self-scan-yield`; `org.sweet.sweetwpa` and `/usr/libexec/sweetwpa`
  twice each (plist text and log format).
- Pre-ring `logs/raw/ring-wifi-join-boot98-pre-20261205.bin` holds
  `sweettime=1796459482` (attempt 97). HFSX preflight read-only: `HX`, `ver=5`,
  `blk=0x1000`, `total=0x400000`, `free=0x000301e7`.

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
