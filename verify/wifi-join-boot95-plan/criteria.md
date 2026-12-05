# Wi-Fi open-network join, attempt 95 (#325) — pre-boot criteria

2026-12-05. Freeze before the device boot; results go to `result.md`.

## Starting point

[`../wifi-join-boot94-plan/result.md`](../wifi-join-boot94-plan/result.md):
every open attempt began ~30 s late (`join finished: result=2` always precedes
`self-join-auth`, no scan marker in between), which pins the stall on
`nw_cfg80211_begin_attempt()` calling `dev_close()` from the thread that drains
the wireless worker. The join was then aborted by the periodic UI rescan
(`self-join-abort a=0x2 b=0x4`) with auth-frame traffic already arriving.

## Scope and candidate

Planned total attempt **95**, budget before attempt **94/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring. No flash/erase, no HFS+ write, no GPU probe.

Candidate: `images/shim-iosroot-adsp.img` from run `47494088252` titled
`xnu #325 (workflow_dispatch)`, commit `1bcca1e`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 65,204,224 bytes, SHA-256
  `e441d449fff7631663917bb819f41aa4b8d6684450033861f6b62fc8d33f7fe0`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `ab5a4de47b78b934af5e32d22b8da2796f90916e76734fff1cc8ad67c90257fd`
  (`CNTP_CTL_EL0` once at `0x4d2348`; 0 in image).
- Identity `sweettime=1796456511`, 502-byte cmdline, `cpus=8`, KEEPALIVE.
- Image grep, each exactly once: `self-join-auth`, `self-join-assoc`,
  `self-join-abort`, `self-join-last`, `self-join-keyed`.
- Pre-ring `logs/raw/ring-wifi-join-boot95-pre-20261205.bin`, holds
  `sweettime=1796455098`. HFSX preflight read-only: `HX`, `ver=5`, `blk=4096`,
  `free=0x00030182`.

Change versus attempt 94:
- `nw_cfg80211_control.c: nw_cfg80211_begin_attempt()` no longer stops and
  restarts the netdev; it lapses the generation and returns. mac80211 aborts its
  own pending auth/assoc, and teardown remains on the power path.
- a UI scan aborts a join only after a **4 s** grace
  (`SWEET_JOIN_ABORT_GRACE_MS`), so a join waiting on the auth result is not
  killed by the periodic rescan.
- the abort marker now also prints `self-join-last` (kind/op/status/seq).

Local gates: `tools/test_wifi_join_host.py` 11 scenarios (including the abort
grace); `clang -mkernel -Wall -Wextra -Wformat=2 -Werror -fsyntax-only` on the
runtime; the control file compiles with the bundle's own flag set;
`tools/ci_replay.sh`.

## Decision gates

| Gate | Required evidence |
| --- | --- |
| Identity | `sweettime` matches; fresh ring window. |
| No stall | After `join: layout`, `self-join-auth` follows within ~1 s, and at least one `self-scan-*`/`req` marker appears between them. `join finished: result=2` must **not** precede the first auth. |
| Sequencing | `self-join-assoc` only after the auth result; no `a=0x2` (BUSY) from `self-join-failed`. |
| Progress | Success chain `auth → assoc → port → up` + `join finished: result=0`; or a specific failure: `0x4` AUTH_FAILED, `0x8` NOT_FOUND, `self-join-noauth`. |
| Abort policy | A rescan during a join leaves `self-join-abort` **absent** within the first 4 s; if it does fire later, `self-join-last` is recorded. |
| Keyed | `self-join-keyed` + `result=5`, immediate. |
| Stability | No panic; no `SWEET Wi-Fi shim reported a fatal error`. |

## Explicit non-claims

No WPA2, PMF, DHCP or throughput claim. A `NOT_FOUND` here means the BSS entry
our snapshot named carries a different SSID IE (one AP MAC, several SSIDs); the
directed-scan-before-join change is then the next round.
