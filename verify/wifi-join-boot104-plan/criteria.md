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

Candidate: `images/shim-iosroot-adsp.img` from the `xnu #337` run (commit
`a222e75`, run id recorded in `result.md`) plus a local `CNTP_CTL_EL0` patch and
`KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`; hashes appended before the boot.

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
