# Station daemon config, attempt 104 (#337) — pre-boot criteria

2026-12-05. Frozen before the boot; results go to `result.md`.

## Starting point

Attempt 103 completed the start path and started the daemon, which then said:

```
Reading configuration file '/usr/libexec/sweetwpa.conf'
Failed to read or parse configuration '/usr/libexec/sweetwpa.conf'.
```

That message carries no reason: this wpa_supplicant prints the `fopen` errno only
under `-y`. See [`../wifi-join-boot103-plan/result.md`](../wifi-join-boot103-plan/result.md).

## Scope and candidate

Planned total attempt **104**, budget before attempt **103/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring.

Candidate: `images/shim-iosroot-adsp.img` from run `47517870912` titled
`xnu #337 (workflow_dispatch)`, commit `a222e75`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 66,056,192 bytes, SHA-256
  `25f30473bbbc0e56cbb2bef6da24a9f7ee0b024ccfdc3f7a4004667b2736e3e2`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `f3db942b41c069390fb08856f40c2323f581d323f87a766ec3ee0cc70c7d1a54`
  (`CNTP_CTL_EL0` once at `0x59e348`; 0 in kernel and image).
- Identity `sweettime=1796473577`; `cpus=8`, KEEPALIVE.
- Payloads: daemon 0xbe120 = 778,528 B; shim `0x10f90` = **69,520 B**, signed
  `Identifier=com.apple.launchd_cache_loader`.
- Grep, each once: `SWEET WPA: config readback=%d bytes=%u first=%02x`,
  `SWEET SHIM: config %s ok bytes=%d`, `SWEET SHIM: supervisor uid=%d config=%s`.
- Pre-ring `logs/raw/ring-wifi-join-boot104-pre-20261205.bin` holds
  `sweettime=1796471990` (attempt 103). HFSX preflight read-only: `HX`, `ver=5`,
  `blk=4096`, `total=4194304`, `free=0xa8fc7`.
- Budget note: the operator raised the total to **150** attempts; Wi-Fi work is
  paused in favour of GPU if it is still unsolved at that point.

Change versus attempt 103:
- the supervisor verifies the config before each start, repairs it from its own
  copy when missing or empty (fallback `/tmp/sweetwpa.conf`), and logs
  `SWEET SHIM: config <path> ok bytes=<n>` / `open errno=<n>` / `wrote=<n>`;
- the daemon runs with `-y`, so it prints the file and errno it cannot open;
- `0308` reads the config back after writing and logs
  `SWEET WPA: config readback=<rc> bytes=<n> first=<byte>`;
- the supervisor's stdout is unbuffered (a console is not a tty, and the process
  never exits).

## Decision gates

| Gate | Evidence |
| --- | --- |
| Kernel write | `SWEET WPA: config readback=0 bytes=<n> first=23` — `0x23` is `#`. |
| Shim view | `SWEET SHIM: config /usr/libexec/sweetwpa.conf ok bytes=<n>` (or the errno it hit, then `repaired in place`). |
| Daemon starts | no usage text, no `Failed to read or parse configuration`; the next lines are `wlan0:`/driver output. |
| Port owned | no `self-scan-attach`; `self-scan-yield` once. |
| Scans answered | Settings lists hotspots. |
| Open network | `join finished: result=0` + DHCP. |
| WPA2 | `WPA: Key negotiation completed`, `result=0`, DHCP. |
| Stability | No panic. |

## Recovery

`sweetwpa=0` restores `<path>.real` over the loader before launchd starts
(proven on attempt 100).

## Explicit non-claims

No throughput, roaming, PMF/SAE or 6 GHz claim.
