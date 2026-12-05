# boot95 result: **open-network association + DHCP works** (#325, `sweettime=1796456511`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **95/120**.
- Candidate: run `47494088252` (`xnu #325`, commit `1bcca1e`), image
  `images/shim-iosroot-adsp.img` 65,204,224 B SHA-256 `e441d449…`, CNTP NOP at
  `0x4d2348`, `sweettime=1796456511`, 502-byte cmdline, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-join-boot95-20261205.bin`, decoded
  `logs/ring-wifi-join-boot95-20261205.txt`. Identity matches.

## The first attempt completed end to end

```
join: layout=592 ssid_len=25 bssid=0 key_len=0 cipher=0
self-join-auth  a=0x985 b=0                       (2437 MHz)
wlan0: authenticate with … / send auth (try 1/3)
wlan0: authenticated
self-join-assoc a=0x985 b=0
wlan0: associate with … / RX AssocResp … status=0 aid=1
wlan0: associated
self-join-port  a=0 b=0
join finished: result=0
event 9 / 2 / 3 / 4                               (assoc done, ssid, bssid, link)
self-join-up    a=0x19 b=0x985                    (SSID 25 bytes, 2437 MHz)
dhcp out type 1, dhcp in type 5 yiaddr 10.212.125.234
configd en0 add address 10.212.125.234
```

So: **authentication → association → authorized port → iOS link event → DHCP
lease**, and `configd` put the address on `en0`. The data path carries DHCP
offer/request/ack, which is the first proof that unicast L2 works both ways.

The 30 s stall from boot92/94 is gone: `join: layout` and `self-join-auth` are
two lines apart.

## What still did not work, and why

| Symptom (operator) | Cause |
| --- | --- |
| The list shows one MAC with several SSIDs; tapping an open one asked for a password | Stale BSS entries. `scan()` never asked cfg80211 to expire earlier results, so a renamed SSID stayed next to the fresh one under the same BSSID and the UI mixed their capabilities. |
| A second join failed (`self-join-failed a=0x4`, mac80211 "authentication … timed out") | We never deauthenticated. iOS dropped the address (`configd en0 delete 10.212.125.234`) and re-joined, but the AP still had us associated and ignored the auth frames of the new attempt. |

Attempt 2 and 3 in the ring are exactly that: `AUTH_FAILED` after three mac80211
tries, because the station was already associated.

## Next

`#326` (`a45da51`): `scan()` sets `NL80211_SCAN_FLAG_FLUSH`; a
`DISCONNECT_REQUEST` sends a real `DEAUTHENTICATE`. Criteria in
[`../wifi-join-boot96-plan/criteria.md`](../wifi-join-boot96-plan/criteria.md).

Budget after this round: **95/120**. Open-network Wi-Fi is functionally done
pending those two cleanups; WPA2 still needs the userspace supplicant.
