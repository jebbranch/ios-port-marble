# boot96 result: open-network join again, UI still spinning (#326, `sweettime=1796458022`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **96/120**.
- Candidate: run `47495999068` (`xnu #326`, commit `a45da51`), image
  `images/shim-iosroot-adsp.img` SHA-256 `6972beb6…`, CNTP NOP at `0x4d2348`,
  `sweettime=1796458022`, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-join-boot96-20261205.bin`, decoded
  `logs/ring-wifi-join-boot96-20261205.txt`. Identity matches.

## What happened

| # | SSID | link result |
| --- | --- | --- |
| 1 | 25 bytes, open | **joined at 5745 MHz** (`self-join-up a=0x19 b=0x1671`), ARP answered both ways (`10.212.125.15` ↔ `10.212.125.226`) |
| 2 | 21 bytes (renamed hotspot), open | `self-join-auth` → `self-join-assoc` → `self-join-failed a=0x5`, `result=2` (associate reply never arrived) |
| 3 | 21 bytes, open | **joined** (`self-join-up a=0x15 b=0x1671`) |

- No `self-deauth` marker: the disconnect never reached the deauth path, because
  `nw_wifi_disconnect()` had already driven the status to idle before our poll
  ran, and the code only deauthenticated while the status was still `UP`.
- Operator: the UI kept the join spinner, showed the "unsecured network" banner
  (so iOS does know it is open), and after renaming the hotspot the next join
  reported failure; the AP-side rename blip explains attempt 2.

## Verdict

Association, DHCP and the data path are stable across rounds: two of three
attempts reached `result=0`, and ARP exchanges prove bidirectional unicast.
What is still missing is the **UI state hand-off**:

- `kAssociateResult` returned `1` (`kAssocOk`) and `kState` returned `4` (run) at
  the moment of the join, yet Settings never drew the checkmark.
- the failed retry surfaced as `type 21 = 21` (`kAssocBadKey`) although mac80211
  had reported an authentication *timeout*; `NW_CONTROL_AUTH_FAILED` maps to
  `NW_RES_BAD_KEY`, and iOS answers a bad key by deleting the network and asking
  for the password.
- `kCurrentNetwork` (type 103, requested 99 times in this ring) answers `ENOENT`
  whenever the BSS has left the scan cache, which is exactly when a UI asks what
  the station is connected to.

## Next

`#327` (`a3f4038`): new patch
[`0307-sweet-wifi-current-network-status.patch`](../../xnu/patches/0307-sweet-wifi-current-network-status.patch)
answers `kCurrentNetwork` from the live status with a CI-gated marker, and traces
every Apple80211 request for the first 400 after a join; the runtime now reports
timeouts as timeouts and deauthenticates the BSSID it actually joined. Criteria
in [`../wifi-join-boot97-plan/criteria.md`](../wifi-join-boot97-plan/criteria.md).

Budget after this round: **96/120**.
