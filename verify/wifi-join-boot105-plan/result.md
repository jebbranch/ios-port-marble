# boot105 result: config accepted, driver refused the interface name (#338, `sweettime=1796475020`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **105/150**.
- Candidate: run `47520044415` (`xnu #338`, commit `9bef9ee`), image
  `images/shim-iosroot-adsp.img` SHA-256 `43b8ced2…`, CNTP NOP at `0x59e348`,
  `sweettime=1796475020`, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-join-boot105-20261205.bin`, decoded
  `logs/ring-wifi-join-boot105-20261205.txt` (3,452 lines). Identity matches.

## What happened

The configuration gate is **passed** for the first time: the daemon read the file
and echoed its contents.

```
665  SWEET SHIM: config /usr/libexec/sweetwpa.conf wrote=64 errno=0
666  SWEET SHIM: config /usr/libexec/sweetwpa.conf ok bytes=64
667  SWEET SHIM: config /usr/libexec/sweetwpa.conf written
669  exec sweetwpa
672  Initializing interface 'wlan0' conf '/usr/libexec/sweetwpa.conf' driver 'sheng'
676  wlan0: Failed to initialize driver interface
677  Failed to add interface wlan0
```

No `Line N:` and no `Failed to read or parse` — `ap_scan=1` parses, so the
previous round's content bug is closed.

The next failure is `sheng_init()` in `userspace/driver_sheng.c`, whose first
statement is:

```c
if (os_strcmp(ifname, "en0")) return NULL;
```

The supervisor passed `-i wlan0`, so the driver refused before it touched the
radio, and it returned NULL without printing anything: the only line the user
sees is wpa_supplicant's own `Failed to initialize driver interface`. Twenty-odd
retries then produced no further output for the same reason.

## Verdict

A one-string mismatch, plus a silent return that hid it. The interface the port
exposes is `en0`; the driver was always right, the caller was wrong.

## Next

`#339`: start the daemon with `-i en0`, accept both spellings in `sheng_init()`,
and make every bail-out in it name itself (no MAC, no cipher list, no CCMP,
`max_scan_ssids` out of range, unwatchable socket). The daemon is rebuilt from
those sources. Criteria in
[`../wifi-join-boot106-plan/criteria.md`](../wifi-join-boot106-plan/criteria.md).

Budget after this round: **105/150**.
