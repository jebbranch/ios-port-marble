# Wi-Fi open-network join, attempt 97 (#327) — pre-boot criteria

2026-12-05. Freeze before the device boot; results go to `result.md`.

## Starting point

[`../wifi-join-boot96-plan/result.md`](../wifi-join-boot96-plan/result.md):
association + DHCP + ARP are stable, but Settings keeps the join spinner. At the
join, `kAssociateResult=1` (`kAssocOk`) and `kState=4` (run) were correct, so the
gap is in what the UI reads afterwards: `kCurrentNetwork` is `ENOENT` once the
BSS leaves the scan cache, and a timeout was reported as `kAssocBadKey`.

## Scope and candidate

Planned total attempt **97**, budget before attempt **96/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring. No flash/erase, no HFS+ write, no GPU probe.

Candidate: `images/shim-iosroot-adsp.img` from run `47498108437` titled
`xnu #327 (workflow_dispatch)`, commit `a3f4038`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 65,204,224 bytes, SHA-256
  `4cd45def4ff03ed358bb95f02621c287e391a4198fd807f53e889c8d0b36b106`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `3d0fcf9d62c20e6a36e9ea7c883d6dc5ada93df34476b4cbb6473e493c6658bc`
  (`CNTP_CTL_EL0` once at `0x4d2348`; 0 in image).
- Identity `sweettime=1796459482`, 502-byte cmdline, `cpus=8`, KEEPALIVE.
- Kernel grep: `current network from live status` 1, `self-deauth` 1,
  `self-join-auth` 1 — the 0307 patch and both runtime changes are in.

Change versus attempt 96:
- new `xnu/patches/0307-sweet-wifi-current-network-status.patch`:
  `kCurrentNetwork` falls back to the live status when the BSS is not in the scan
  cache, logging `current network from live status state=%u` (CI marker gate),
  and traces every Apple80211 request for the first 400 after a join begins.
- runtime: `AUTH_TIMEOUT`/`ASSOC_TIMEOUT` report `TIMED_OUT`, not `AUTH_FAILED`
  (which iOS renders as a wrong key and deletes the network for).
- runtime: a disconnect deauthenticates the BSSID actually joined, even after
  the status has fallen back to idle.

Local gates: `tools/test_wifi_join_host.py` 12 scenarios; `clang -mkernel
-Werror` on the runtime; the 0307 patch verified to apply cleanly onto the file
0304 creates and to reproduce the edited file byte-for-byte.

## Decision gates

| Gate | Required evidence |
| --- | --- |
| Identity | `sweettime` matches; fresh ring window. |
| Patch applied | CI marker `current network from live status state=%u` present in the kernel; if the ring logs the fallback line, the path is exercised. |
| Join | `self-join-auth → assoc → port → up`, `result=0`, DHCP lease, ARP answered. |
| UI | Settings ends on the connected state (checkmark / network marked current) without a password prompt; the operator's description is the authority here. |
| Trace | The ring holds a contiguous run of `req` lines right after `join: layout`, including type 103 (`kCurrentNetwork`) and the value it returned. Record the sequence; it is the deliverable if the checkmark still does not appear. |
| Deauth | After disconnect or Wi-Fi off/on, `self-deauth` appears and a re-join reaches `result=0`. |
| Stability | No panic; no `SWEET Wi-Fi shim reported a fatal error`. |

## Explicit non-claims

No WPA2/PMF claim. If the checkmark still fails, this round's deliverable is the
request trace, and the next change is chosen from it rather than guessed.
