# Wi-Fi open-network join, attempt 96 (#326) — pre-boot criteria

2026-12-05. Freeze before the device boot; results go to `result.md`.

## Starting point

[`../wifi-join-boot95-plan/result.md`](../wifi-join-boot95-plan/result.md):
attempt 95 **joined the open network and completed DHCP**
(`wlan0: associated`, `join finished: result=0`, `dhcp in type 5 yiaddr
10.212.125.234`, `configd en0 add address 10.212.125.234`). Two cleanups
remained: stale BSS entries (one BSSID displayed under several SSIDs, and an
open network prompting for a password), and no deauthentication, so a re-join
was ignored by the AP (`self-join-failed a=0x4`).

## Scope and candidate

Planned total attempt **96**, budget before attempt **95/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring. No flash/erase, no HFS+ write, no GPU probe.

Candidate: `images/shim-iosroot-adsp.img` from run `47495999068` titled
`xnu #326 (workflow_dispatch)`, commit `a45da51`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 65,204,224 bytes, SHA-256
  `6972beb6204da8eb0b37ca975e6058e7655caee3bdb434bfac07afa49bf03a31`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `df0f15fe03dea6afac905c981c49caca42d34638e231c3a1f985a6b7b83e97b4`
  (`CNTP_CTL_EL0` once at `0x4d2348`; 0 in image).
- Identity `sweettime=1796458022`, 502-byte cmdline, `cpus=8`, KEEPALIVE.
- Image grep: `self-deauth`, `self-join-auth`, `self-join-up` each once.
- Pre-ring `logs/raw/ring-wifi-join-boot96-pre-20261205.bin` holds
  `sweettime=1796456511`. HFSX preflight read-only: `HX`, `ver=5`, `blk=4096`.

Change versus attempt 95:
- `nw_cfg80211_control.c: scan()` sets `NL80211_SCAN_FLAG_FLUSH`, so entries
  from earlier scans expire once a scan completes (`cfg80211_scan` handles the
  flag at scan-done).
- `sweet_wifi_runtime.c`: a `NW_CONTROL_DISCONNECT_REQUEST` event queues a real
  `DEAUTHENTICATE` (current BSSID, reason 3) on the runtime thread; it works
  whether or not a join is in flight, and prints `self-deauth`.
- host test: 12 scenarios, new one asserts the deauth attributes and the idle
  case.

Local gates: `tools/test_wifi_join_host.py`; `clang -mkernel … -Werror` on the
runtime; the control file compiles with the bundle's own flag set;
`tools/ci_replay.sh`.

## Decision gates

| Gate | Required evidence |
| --- | --- |
| Identity | `sweettime` matches; fresh ring window. |
| Join still works | `self-join-auth → assoc → port → up`, `join finished: result=0`, DHCP lease and `configd en0 add address`. |
| Fresh list | After a scan, the Settings list shows **no SSID that the current beacons do not advertise**, and one BSSID is not shown under two names. `self-scan-finish a=0` with the expected BSS count. |
| No password prompt | Tapping the open SSID goes straight to connecting (iOS does not ask for a key). |
| Deauth | After the operator disconnects or re-taps, `self-deauth` appears and the next join reaches `result=0` again (no `a=0x4` AUTH_FAILED). |
| Stability | No panic; no `SWEET Wi-Fi shim reported a fatal error`. |

## Explicit non-claims

No WPA2/PMF claim (still needs the userspace supplicant), no throughput claim.
`NL80211_SCAN_FLAG_FLUSH` may briefly empty the list between scans; if that shows
up, the note goes into the result rather than changing the flag mid-round.
