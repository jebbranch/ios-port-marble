# Wi-Fi open-network join, attempt 98 (#328) — pre-boot criteria

2026-12-05. Freeze before the device boot; results go to `result.md`.

## Starting point

Attempt 97 refused five joins with `NOT_FOUND`: the scan flush added in #326
dropped the BSS the UI was still listing (see
[`../wifi-join-boot97-plan/result.md`](../wifi-join-boot97-plan/result.md)).
The deauth path is confirmed working (`self-deauth` before every attempt), and
the 0307 request trace captured the unassociated UI sequence.

## Scope and candidate

Planned total attempt **98**, budget before attempt **97/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring. No flash/erase, no HFS+ write, no GPU probe.

Candidate: `images/shim-iosroot-adsp.img` from the `xnu #328` run (commit
`0211073`) plus a local `CNTP_CTL_EL0` patch and `KEEPALIVE=1 CPUS=8
scripts/mkimage.sh`; hashes and marker grep appended before boot.

Change versus attempt 97:
- `scan()` no longer sets `NL80211_SCAN_FLAG_FLUSH`.
- a join that cannot resolve its BSSID sends one scan on the control channel,
  waits up to 3 s, resolves again, and only then reports `NOT_FOUND`
  (`self-join-scan` marker first).

Local gates: `tools/test_wifi_join_host.py` 13 scenarios; `clang -mkernel
-Werror` on the runtime; the control file compiles with the bundle flag set.

## Decision gates

| Gate | Evidence |
| --- | --- |
| Identity | `sweettime` matches; fresh ring window. |
| Join | `self-join-auth → assoc → port → up`, `result=0`, DHCP lease, ARP answered. |
| Retry path | If the first resolve misses, `self-join-scan` appears once and the join still reaches `result=0`; `self-join-nobss` only after that scan. |
| UI | Settings settles on the connected network (checkmark) and does not show "move closer". |
| Connected trace | After `result=0` the ring holds the `req` run: `type 103` answers `0` with a result, or the `current network from live status state=%u` fallback fires. This is the deliverable if the checkmark still fails. |
| Deauth | `self-deauth` before a re-join, and the re-join succeeds. |
| Stability | No panic; no `SWEET Wi-Fi shim reported a fatal error`. |

## Explicit non-claims

No WPA2/PMF claim. The UI hand-off is still unproven in the connected case; this
round exists to reach it with the trace on.
