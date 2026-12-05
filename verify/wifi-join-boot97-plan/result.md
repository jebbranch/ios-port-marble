# boot97 result: join refused with NOT_FOUND (#327, `sweettime=1796459482`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **97/120**.
- Candidate: run `47498108437` (`xnu #327`, commit `a3f4038`), image
  `images/shim-iosroot-adsp.img` SHA-256 `4cd45def…`, CNTP NOP at `0x4d2348`,
  `sweettime=1796459482`, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-join-boot97-20261205.bin`, decoded
  `logs/ring-wifi-join-boot97-20261205.txt`. Identity matches.

## What happened

Five attempts, all identical:

```
self-deauth a=0 b=0                        ← the new deauth path works
join: layout=592 ssid_len=21 bssid=0 key_len=0 cipher=0
req 1064: type 20 set len 592 -> 0         ← the UI's kAssociate is accepted
req 1065: type 103 get -> 2 (ENOENT)       ← kCurrentNetwork, station not associated
self-join-nobss a=0x15 b=0                 ← our resolver has no BSS for this SSID
self-join-failed a=0x8 b=0                 ← NOT_FOUND
join finished: result=1                    ← iOS: "move closer and try again"
```

The operator saw exactly that alert. `self-deauth` appearing before every attempt
confirms the disconnect fix; the failure is `NOT_FOUND`, not a radio problem.

## Verdict

`NL80211_SCAN_FLAG_FLUSH` (added in #326) expires every BSS the last scan did not
return, so a network the UI still lists — the hotspot was renamed and restarting
— disappears from cfg80211 the moment it is tapped. That is a regression this
project introduced, not an iOS-side limitation.

The 0307 request trace works (1613 `req` lines), and it shows the sequence the UI
uses while *unassociated*: `kAssociate` → repeated `kCurrentNetwork` (ENOENT) →
`kBssid` (ENOENT) → `kSsid` (ENOENT) → error. `current network from live status`
never fires because the station never associated in this round, so the
connected-case question from boot96 is still open.

## Next

`#328` (`0211073`): the flush is gone, and a join that cannot resolve its BSS
asks for one scan on the control channel itself, waits up to 3 s, resolves again,
and only then reports NOT_FOUND. Criteria in
[`../wifi-join-boot98-plan/criteria.md`](../wifi-join-boot98-plan/criteria.md).

Budget after this round: **97/120**.
