# boot103 result: the daemon finally speaks (#336, `sweettime=1796471990`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **103/120**.
- Candidate: run `47515834520` (`xnu #336`, commit `0874eb3`), image
  `images/shim-iosroot-adsp.img` SHA-256 `04fd293a…`, CNTP NOP at `0x59e348`,
  `sweettime=1796471990`, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-join-boot103-20261205.bin`, decoded
  `logs/ring-wifi-join-boot103-20261205.txt` (2,735 lines). Identity matches.

## What happened

Settings listed no hotspots again, and the ring now says why — the daemon ran and
printed its own reason:

```
233  SWEET WPA: shim installed=0 bytes=68960 path=/usr/libexec/launchd_cache_loader
234  SWEET WPA: installer binary=0 job=0 config=0 bytes=778528 staged=1
673  exec launchd_cache_loader
675  exec launchd_cache_loader.real
678  exec sweetwpa
     wpa_supplicant v2.12
     Successfully initialized wpa_supplicant
     Initializing interface 'wlan0' conf '/usr/libexec/sweetwpa.conf' driver 'sheng'
     Reading configuration file '/usr/libexec/sweetwpa.conf'
     Failed to read or parse configuration '/usr/libexec/sweetwpa.conf'.
     Failed to add interface wlan0
696  0 Found valid port: 7683 Valid: 1
706  Cache sent to launchd successfully
```

`exec sweetwpa` appears 47 times, each exiting within a second on that same
config error, so the control port never had a client: with the kernel responder
yielding (`self-scan-yield`), nothing answered scans. `self-scan-attach` and
`self-scan-ui-sent` are both absent from the ring, which is exactly what an
unattached port looks like.

## Why the message had no reason

`wpa_config_read()` returns NULL silently when `fopen()` fails: the "Failed to
open config file '<path>', error: <errno>" branch is guarded by
`params.show_details`, which only `-y` sets. So the one line that would name the
problem is never printed by default, and the parse itself never ran.

Two candidates remain and the ring cannot separate them yet:

1. the file the kernel wrote is not visible to the daemon (write reported 0,
   `vnode_close(FWASWRITTEN)` returned 0);
2. the file is present but not openable (ownership/permissions on the new
   catalog entry).

The `/usr/libexec/sweetwpa` binary written by the same helper in the same pass
does exec, so the directory and the write path both work.

## Verdict

The start path is finished: shim accepted, loader keeps its launchd port, cache
delivered, boot completes, daemon started. The remaining fault is the daemon's
configuration file, and it is a diagnosis gap as much as a bug: the daemon's own
reason was suppressed by default.

## Next

`#337`: the supervisor checks the config before every daemon start, repairs it
from its own copy when missing or empty (falling back to `/tmp`), logs open
result/byte count/errno, and passes `-y` so the daemon names the file and errno
itself. `0308` reads the config back after writing it and logs
`config readback=<rc> bytes=<n> first=<byte>`. Criteria in
[`../wifi-join-boot104-plan/criteria.md`](../wifi-join-boot104-plan/criteria.md).

Budget after this round: **103/120**.
