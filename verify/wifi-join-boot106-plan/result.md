# boot106 result: Wi-Fi joins real networks, open and WPA2-PSK (#339, `sweettime=1796476880`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **106/150**.
- Candidate: run `47522824901` (`xnu #339`, commit `1a3cb1a`), image
  `images/shim-iosroot-adsp.img` SHA-256 `41be06fd…`, CNTP NOP at `0x59e348`,
  `sweettime=1796476880`, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-join-boot106-20261205.bin`, decoded
  `logs/ring-wifi-join-boot106-20261205.txt` (4,545 lines). Identity matches.
- Operator: "活了！带加密的WiFi可以链接了！"

## What happened

1. The daemon starts on `en0`. Its first attempt still loses the race with the
   radio (`sheng: native INFO failed: Resource temporarily unavailable`, one
   occurrence, ~2 s after early boot); the supervisor's 3 s retry then succeeds
   and the daemon keeps the control port for the rest of the boot
   (`exec sweetwpa` 5 times, no further errors).
2. Settings lists real access points — 32 `scan-complete` events, six APs per
   scan (`CMCC-EDU`, `HUAWEI-1CJ5C0`, `CMCC-2axD`, `TP-LINK_0B98`,
   `NVRE17289249`, and the 5 GHz `玩原神！玩原神`).
3. Two joins, both complete:

```
wlan0: authenticate with …
wlan0: send auth (try 1/3)
wlan0: authenticated
wlan0: associate with … (try 1/3)
wlan0: RX AssocResp from … (capab=0x431 status=0 aid=1)
wlan0: associated
SWEET WIFI NET: join finished: result=0
SWEET WIFI NET: dhcp in type 5 yiaddr 10.212.125.48
SWEET NET: configd en0 add address 10.212.125.48
…
SWEET WIFI NET: join finished: result=0
SWEET WIFI NET: dhcp in type 5 yiaddr 192.168.179.48
SWEET NET: configd en0 add address 192.168.179.48
```

The second lease (`192.168.179.0/24`) is the operator's phone hotspot and is the
WPA2-PSK case: association plus the four-way handshake run through the daemon
(`driver_sheng` → `NW_CONTROL_TX_EAPOL`/`RX_EAPOL` → `SET_KEY` → `SET_PORT`).

4. `self-join` markers are **0** and `self-scan-ui-sent` is **0**: the kernel-side
   responder stayed out of the way (`self-scan-yield` once), so scan, join and
   key exchange were all the daemon's.

## Verdict

**Milestone.** Wi-Fi works end to end on the real device: scan → associate →
(WPA2 handshake) → DHCP → address on `en0`, for both an open network and
WPA2-PSK.

Known residue, not blockers:

- `type 103` (`kCurrentNetwork`) still answers `2 (ENOENT)` once the BSS ages out,
  so the Settings checkmark can be late or missing even while the link is up
  (0307's fallback only fires when the station is associated *and* the BSS is
  gone; the observed sequence is the unassociated one).
- 6 GHz, PMF/SAE and roaming are unverified.
- Bluetooth untouched.

## Cost

106 boots to this point; the operator raised the cap to 150, GPU is next.
