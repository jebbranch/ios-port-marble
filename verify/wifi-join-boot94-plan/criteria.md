# Wi-Fi open-network join, attempt 94 (#324) — pre-boot criteria

2026-12-05. Freeze before the device boot; results go to `result.md`.

## Starting point

Attempt 93 (`#323`, `sweettime=1796453645`) proved the control plane is alive:
AUTHENTICATE returned real statuses, and mac80211 transmitted real auth frames.
It failed on two separate things, both recorded in
[`../wifi-join-boot93-plan/result.md`](../wifi-join-boot93-plan/result.md):

- we associated before the auth result arrived, so `ASSOCIATE` came back `-EBUSY`;
- the AP never answered the auth frames, and that auth raced a scan that was
  finishing at the same moment.

## Scope and candidate

Planned total attempt **94**, budget before attempt **93/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring. No flash/erase, no HFS+ write, no GPU probe.

Candidate: `images/shim-iosroot-adsp.img` from run `47491944406` titled
`xnu #324 (workflow_dispatch)`, commit `d5695fe`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 65,204,224 bytes, SHA-256
  `faa8297c185ef74b48644469549a9c2fcee30ac5b1570849709501e1c0ce4b42`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `5c818b8224d8b3dd0bc5bc122733af753419c1dbacabb2040a10961b52543296`
  (`CNTP_CTL_EL0` once at `0x4d2348`; 0 in image).
- Identity `sweettime=1796455098`, 502-byte cmdline, `cpus=8`, KEEPALIVE.
- Image grep, each exactly once: `self-join-auth`, `self-join-assoc`,
  `self-join-noauth`, `self-join-last`, `self-join-keyed`.
- Pre-ring `logs/raw/ring-wifi-join-boot94-pre-20261205.bin`, decoded
  `logs/ring-wifi-join-boot94-pre-20261205.txt`, holds `sweettime=1796453645`.
- HFSX preflight (read-only): `HX`, `ver=5`, `blk=4096`, `total=4194304`,
  `free=0x0003015f`.

Change versus attempt 93 (`sweet_wifi_runtime.c` only):
- `AUTHENTICATE` reply ⇒ `AUTH_RESULT_WAIT` (6 s, mac80211's own three tries),
  not `ASSOCIATE`. The transition to `ASSOCIATE` happens on the
  `NW_CONTROL_AUTH_FRAME` event with status 0, mirroring wpa_supplicant.
- `AUTH_FRAME` with a non-zero status, or `AUTH_TIMEOUT`/`ASSOC_TIMEOUT`,
  become `REPORT_RESULT` instead of a hang.
- a scan that was already running is allowed to finish (bounded 3 s) before the
  first auth, so it is not an off-channel attempt.
- `self-join-noauth` marks a missing auth result; the failure report then carries
  `AUTH_FAILED`.

Local gates: `tools/test_wifi_join_host.py` 11 scenarios (real source, real wire
codec), `clang -mkernel -Wall -Wextra -Wformat=2 -Werror -fsyntax-only`,
`tools/ci_replay.sh`.

## Decision gates

| Gate | Required evidence |
| --- | --- |
| Identity | `sweettime` matches; fresh ring window. |
| Sequencing | `self-join-assoc` appears **after** mac80211's auth result, and no `-EBUSY` (`a=0x2`) is reported by `self-join-failed`. |
| Auth outcome | Either `self-join-assoc` (AP answered) or `self-join-failed a=0x4` (`AUTH_FAILED`) / `self-join-noauth`. A `0x4` means the auth frames still go unanswered — a radio/timing question, not a control-plane one. |
| Success | `self-join-auth` → `self-join-assoc` → `self-join-port` → `self-join-up`, `join finished: result=0`, Settings shows the network joined. |
| Keyed | `self-join-keyed` + `join finished: result=5`, no 30 s wait. |
| Stability | No panic; no `SWEET Wi-Fi shim reported a fatal error`. |

## Explicit non-claims

No WPA2, PMF, DHCP or throughput claim. Attempt A of round 93 also showed that a
UI-listed BSS can be `NOT_FOUND` by the time it is used; that is recorded as a
separate follow-up (rescan before join), not part of this round.
