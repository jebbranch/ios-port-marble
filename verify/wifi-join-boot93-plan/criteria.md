# Wi-Fi open-network join, attempt 93 (#322) — pre-boot criteria

2026-12-05. Freeze before any device boot; record results separately.

## What attempt 92 proved and what it did not

Attempt 92 (`#321`, `sweettime=1796451757`, ring
`logs/ring-wifi-join-boot92-20261205.txt`, `total=174815`, `seq=266`) is a
**failure with a precise signature**:

- `join: layout=592 ssid_len=24 bssid=0 key_len=0 cipher=0` then
  `join finished: result=2` — the open join ran out its 30 s deadline.
- `self-join-auth a=0x1671 b=0` — our AUTHENTICATE for the 5 GHz AP (5745 MHz)
  was accepted into the control queue (`rc=0`), and after that **nothing**: no
  `self-join-assoc`, no reply of any status, no `AUTH_FRAME`.
- `self-join-timeout a=0x2` 12 s later, and the keyed attempt never produced
  `self-join-keyed`, so the second `JOIN_REQUEST` also never reached us.
- The Settings list went blank while the join was pending (scans held back for
  the whole 12 s) and no failure reached the UI.

So the open question is narrow: **is the AUTHENTICATE reply never produced, or
produced but never delivered?** Attempt 93 answers it with markers, and adds
retries so one lost request cannot consume the join.

## Scope and candidate

Planned total attempt **93**, budget before attempt **92/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight, with a
fresh pre-ring. No flash/erase, no HFS+ write, no GPU probe.

Candidate: `images/shim-iosroot-adsp.img` built from run `47490023611` titled
`xnu #323 (workflow_dispatch)`, commit `abe04d4`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 65,204,224 bytes, SHA-256
  `64b9ea9e85d3d2b8d6406e5894a49d7d719b07da7c01c9cfc7a77430b089a229`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `db909e89cf4228bf89b8da6bd759279b17c64315aa09bedcd80bd23fe1581a09`
  (`CNTP_CTL_EL0` patched once at `0x4d2348`; 0 in kernel and image).
- Identity: `sweettime=1796453645`, 502-byte cmdline, `cpus=8`, `KEEPALIVE=1`.
- Image grep, each exactly once: `self-join-auth`, `self-join-retry`,
  `self-join-last`, `self-join-abort`, `self-join-keyed`, `self-join-up`.
- Pre-ring: `logs/raw/ring-wifi-join-boot93-pre-20261205.bin`, decoded
  `logs/ring-wifi-join-boot93-pre-20261205.txt`, `total=174815`, holds the
  attempt-92 identity `sweettime=1796451757`.
- HFSX preflight (read-only, `skip=53529600` +1024): `HX`, `ver=5`,
  `blk=4096`, `total=4194304`, `free=0x0003013e`.

Change versus attempt 92 (`sweet_wifi_runtime.c` only):
- Replies are correlated by **sequence number** (the driver echoes ours) instead
  of generation, so a generation change cannot swallow an answer.
- Every inbound message on our session is counted and the last one recorded;
  a join timeout now prints `self-join-timeout a=<state> b=<replies>` and
  `self-join-last a=<kind<<8|op> b=<status<<8|seq&0xff>`.
- Each request is resent up to 3 times, 1500 ms apart (`self-join-retry`),
  before the join is abandoned.
- Join requests now carry the **freshest generation** reported on the session
  instead of the one captured at `JOIN_REQUEST` time, and a `STALE`/`NOT_READY`
  reply re-enters the retry path instead of failing the join. `native_request`
  rejects a request whose generation moved and stamps its reply with the current
  generation, so the captured generation could never match again.
- A UI scan request aborts a pending join immediately (`self-join-abort`) so
  Settings never sits on an empty list, and the scan request is left for the
  scan state machine.
- Keyed networks still fail fast with `self-join-keyed` + `REPORT_RESULT`.

Local gates passed: `tools/test_wifi_join_host.py` 9 scenarios (real source, real
wire codec, negative controls for wrong sequence, lost reply, retries, UI-scan
abort, assoc rejection, missing BSS, scan-list BSS selection); `clang -mkernel
-Wall -Wextra -Wformat=2 -Werror -fsyntax-only`; `tools/ci_replay.sh`.

## Decision gates

| Gate | Required evidence |
| --- | --- |
| Identity | `sweettime` matches this build; fresh ring window. |
| Join observability | On a join attempt, `self-join-auth` **and** either `self-join-assoc` or `self-join-retry`/`self-join-timeout` with `b=` (reply count) and `self-join-last`. |
| Diagnosis | `b=0` ⇒ the request is never dispatched or the reply never produced. `b>0` with `last` = `REPLY|AUTHENTICATE` ⇒ we dropped it. `b>0` with `last` = `EVENT|AUTH_FRAME` ⇒ auth frames flow but the reply does not. `REPLY|AUTHENTICATE` with status `10` (`STALE`) ⇒ generation churn, which this build now retries. Record the exact values; do not guess. |
| UI behaviour | Re-entering Settings → Wi-Fi while a join is pending returns the hotspot list within ~1 s (`self-join-abort` present if it fired). |
| Keyed network | `self-join-keyed` + `join finished: result=5`, no 30 s hang. |
| Success (only if reached) | `self-join-auth` → `self-join-assoc` → `self-join-port` → `self-join-up`, `join finished: result=0`. |
| Stability | No kernel panic; no `SWEET Wi-Fi shim reported a fatal error`. |

## Explicit non-claims

A pass here does not prove WPA2, PMF, DHCP or throughput. If the open join still
fails, the deliverable of this round is the discriminator above, not a fix.
