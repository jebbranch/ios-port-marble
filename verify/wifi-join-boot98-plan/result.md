# boot98 result: daemon staged, launchd never ran it (#330, `sweettime=1796463336`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **98/120**.
- Candidate: run `47503307865` (`xnu #330`, commit `3422035`), image
  `images/shim-iosroot-adsp.img` SHA-256 `9337ac13…`, CNTP NOP at `0x58e348`,
  `sweettime=1796463336`, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-join-boot98-20261205.bin`, decoded
  `logs/ring-wifi-join-boot98-20261205.txt`. Identity matches.

## What happened

The operator saw **no hotspots at all** in Settings -> Wi-Fi. The ring says why,
and it is not a radio failure:

```
256  SWEET WPA: installer binary=0 job=0 bytes=778528 staged=1
272  load_init_program: attempting to load /sbin/launchd
677  exec launchd_cache_loader
685  Code: /System/Library/xpc/launchd.plist Sig: /System/Library/xpc/launchd.plist.sig
688  cdhash: {…} is trusted
690  Sending validated cache to launchd
1055 SWEET WIFI RUNTIME: net-if-up a=0x8dff b=0x66
1056 SWEET WIFI RUNTIME: self-scan-yield a=0 b=0
```

- The daemon image and its job plist were written (both rc 0, 778,528 bytes), so
  `staged=1` and the kernel responder yielded the control port as designed.
- Nothing ever exec'd the daemon: the kernel logs every `exec`, and
  `/usr/libexec/sweetwpa` is not among them.
- `/usr/libexec/launchd_cache_loader` is the reason: launchd on this OS does not
  read `/System/Library/LaunchDaemons`. The whole job table arrives through one
  **signed** cache that the loader validates (`cdhash … is trusted`) and sends to
  launchd. A plist added after the image was built can never be in that table.

With the port empty and no daemon, no scan request had an answer: hence an empty
list. That also means the "yield" half of #329 is confirmed working, and the
missing half is only *how the daemon gets started*.

## Verdict

Adding a LaunchDaemon plist is the wrong mechanism for this OS. The daemon has to
be started from an exec that already happens at boot, and `launchd_cache_loader`
is that exec.

## Next

`#331`: the boot path installs a shim in place of the loader (keeping the
original as `<path>.real`), which detaches a supervisor that keeps re-execing the
daemon until the kernel control port exists, then execs the real loader with the
same argv. `sweetwpa=0` puts the original back. Criteria in
[`../wifi-join-boot99-plan/criteria.md`](../wifi-join-boot99-plan/criteria.md).

Budget after this round: **98/120**.
