# boot94 result: open-network join, #324 (`sweettime=1796455098`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **94/120**.
- Candidate: run `47491944406` (`xnu #324`, commit `d5695fe`), image
  `images/shim-iosroot-adsp.img` 65,204,224 B SHA-256 `faa8297c…`, CNTP NOP at
  `0x4d2348`, `sweettime=1796455098`, 502-byte cmdline, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-join-boot94-20261205.bin` (`SWEETLOG` v1,
  `total=4194304` — the ring wrapped, `seq=171159`), decoded
  `logs/ring-wifi-join-boot94-20261205.txt`, 3216 lines, 65 scan results.
  Identity matches.

## What happened

Four attempts, in order:

| # | SSID len | key | result |
| --- | --- | --- | --- |
| 1 | 30 | open | `join finished: result=2` at the 30 s deadline, then `self-join-auth a=0x985`, then `self-join-abort a=0x2 b=0x4` |
| 2 | 8 | key 64 hex (PSK) | `self-join-keyed a=0x40` → `self-join-failed a=0x6` → `join finished: result=5`, immediate |
| 3 | 24 | open | `self-join-auth` → `self-join-failed a=0x8` (`NOT_FOUND`) → `result=1` |
| 4 | 25 | open | `join finished: result=2`, then `self-join-auth` again |

Attempt 2 is the designed behaviour: a keyed network is refused at once
(`result=5`) instead of hanging 30 s.

## Verdict

1. **The join still starts ~30 s too late.** Every open attempt prints
   `join finished: result=2` (the caller's own deadline) *before*
   `self-join-auth`, and no `self-scan-*` marker appears in that window, so the
   runtime thread — the thread that also drains the wireless worker — is blocked
   inside `nw_cfg80211_begin_attempt()`. That function's `dev_close()` waits for
   the worker, which cannot run while the caller is the one driving it. This is
   the root cause of both boot92 and boot94.
2. **`self-join-abort a=0x2 b=0x4`** shows the join was aborted by the periodic
   UI rescan while in `AUTH_WAIT`, with **four inbound messages** already
   counted — auth-frame-level traffic arrived while our AUTH *reply* had not.
   The abort also fired too eagerly (no grace at all), killing a join that was
   still progressing.
3. Attempt 3's `NOT_FOUND` matches what the operator observed in the list: one
   AP MAC shows up with several SSIDs. cfg80211 keys a BSS by BSSID/band/
   channel, so the entry our snapshot names can carry a different SSID IE, and
   `cfg80211_get_bss(channel, bssid, ssid, …)` then misses. iOS never sends a
   BSSID (`bssid=0` in every `join: layout` line), so the BSSID is ours to pick
   and the exact match is ours to make — a directed scan for the SSID (a probe
   with the SSID IE) is the upstream answer.

## Next

`#325` (`1bcca1e`): `begin_attempt()` only lapses the generation, and a UI scan
aborts a join only after a 4 s grace. Criteria in
[`../wifi-join-boot95-plan/criteria.md`](../wifi-join-boot95-plan/criteria.md).
If the join still ends `NOT_FOUND`, the directed-scan-before-join change (3
above) is the following round.

Budget after this round: **94/120**.
