# boot93 result: open-network join, #323 (`sweettime=1796453645`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **93/120**.
- Candidate: run `47490023611` (`xnu #323`, commit `abe04d4`), image
  `images/shim-iosroot-adsp.img` 65,204,224 B SHA-256 `64b9ea9e…`, CNTP NOP at
  `0x4d2348`, 502-byte cmdline, `cpus=8`, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-join-boot93-20261205.bin`, decoded
  `logs/ring-wifi-join-boot93-20261205.txt`, `total=162149`; identity matches.

## What happened

Attempt A (5 GHz/2.4 GHz open, 24-byte SSID):

```
SWEET WIFI NET: join: layout=592 ssid_len=24 bssid=0 key_len=0 cipher=0
SWEET WIFI RUNTIME: self-join-auth a=0x985 b=0        (2437 MHz)
SWEET WIFI RUNTIME: self-join-failed a=0x8 b=0        (NOT_FOUND)
SWEET WIFI NET: join finished: result=1
```

Attempt B (same SSID):

```
SWEET WIFI RUNTIME: self-join-auth a=0x985 b=0
SWEET WIFI DRV: 6 wlan0: authenticate with … (local address=…)
SWEET WIFI DRV: 6 wlan0: send auth to … (try 1/3)
SWEET WIFI RUNTIME: self-join-assoc a=0x985 b=0
SWEET WIFI RUNTIME: self-join-failed a=0x2 b=0        (BUSY)
SWEET WIFI NET: join finished: result=6
SWEET WIFI DRV: 6 wlan0: send auth to … (try 2/3)
SWEET WIFI DRV: 6 wlan0: send auth to … (try 3/3)
SWEET WIFI DRV: 6 wlan0: authentication with … timed out
```

## Verdict

1. **The control plane works now.** Generating the request with the freshest
   session generation took the join from "silence for 12 s" to real replies with
   real status codes (`0x8`, `0x2`). No `self-join-last` appeared because no
   stage timed out: every stage got an answer.
2. **Attempt A: `NOT_FOUND`.** `find_bss()` refused because the BSS the UI had
   listed was already older than cfg80211's result lifetime, or was not in the
   list at that instant. A second tap, after a fresh scan, found it.
3. **Attempt B: our sequencing bug.** The AUTHENTICATE *reply* only acknowledges
   that auth started; we treated it as the outcome and sent ASSOCIATE at once,
   which mac80211 answers with `-EBUSY` while `ifmgd->auth_data` is live. That
   ended the join with `result=6` while mac80211 kept retrying auth.
4. **Open question after that bug is fixed:** in attempt B the AP never answered
   the auth frames (`authentication … timed out`). That auth raced with a scan
   finishing (`self-scan-finish a=0x9 b=0x6` right after the auth line), so the
   first frame may have gone out off-channel. Attempt 94 waits for a running
   scan to finish and then reports the auth outcome separately
   (`self-join-failed a=0x4` for AUTH_FAILED), which tells the two apart.
5. UI-side: no panic; Settings stayed usable. The blank-list complaint from
   attempt 92 did not recur (`self-join-abort` did not fire, no 12 s waits).

Budget after this round: **93/120**. Next: `#324` (auth-result handoff) as
attempt 94, criteria in [`../wifi-join-boot94-plan/criteria.md`](../wifi-join-boot94-plan/criteria.md).
