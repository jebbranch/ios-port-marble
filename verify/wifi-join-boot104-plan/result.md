# boot104 result: the file is fine, the contents are not (#337, `sweettime=1796473577`)

- Device `2aa26095` (`marble`), one RAM-only `fastboot boot`, budget **104/150**.
- Candidate: run `47517870912` (`xnu #337`, commit `a222e75`), image
  `images/shim-iosroot-adsp.img` SHA-256 `25f30473…`, CNTP NOP at `0x59e348`,
  `sweettime=1796473577`, KEEPALIVE.
- Ring: `logs/raw/ring-wifi-join-boot104-20261205.bin`, decoded
  `logs/ring-wifi-join-boot104-20261205.txt` (2,489 lines). Identity matches.

## What happened

Settings listed no hotspots again. All three probes answered, and together they
settle it:

```
238  SWEET WPA: config readback=0 bytes=266 first=23      ← kernel: written, 0x23 '#'
677  SWEET SHIM: config /usr/libexec/sweetwpa.conf ok bytes=64   ← shim: readable
678  SWEET SHIM: supervisor uid=0 config=/usr/libexec/sweetwpa.conf
679  exec sweetwpa
     wpa_supplicant v2.12
     Initializing interface 'wlan0' conf '/usr/libexec/sweetwpa.conf' driver 'sheng'
     Reading configuration file '/usr/libexec/sweetwpa.conf'
     Line 5: unknown global field 'update_config=0'.
     Line 5: Invalid configuration line 'update_config=0'.
     Failed to read or parse configuration '/usr/libexec/sweetwpa.conf'.
```

So the file exists, is readable, and parses as far as line 4 (the comments).
`update_config` is not in this build's global table: the daemon is compiled with
`CONFIG_NO_CONFIG_WRITE`, and in `config.c` that field sits inside
`#ifndef CONFIG_NO_CONFIG_WRITE`. One unknown field makes `wpa_config_read()`
return NULL, which is what "Failed to read or parse configuration" reports.

My #336 change had traded one absent field for another: it dropped
`ctrl_interface` (correct) but kept `update_config` (also absent).

## Verdict

Nothing is wrong with the write path, the mount, or permissions. The
configuration is simply a single line this build does not define — a one-line
content bug, and the daemon's message named it as soon as it was allowed to.

## Next

`#338`: the configuration becomes `ap_scan=1` (unconditional in `config.c`), and
the supervisor writes its own copy on every start so the contents cannot drift
from the build. Criteria in
[`../wifi-join-boot105-plan/criteria.md`](../wifi-join-boot105-plan/criteria.md).

Budget after this round: **104/150**.
