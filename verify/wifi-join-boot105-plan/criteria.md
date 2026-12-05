# Station daemon, attempt 105 (#338) — pre-boot criteria

2026-12-05. Frozen before the boot; results go to `result.md`.

## Starting point

Attempt 104 proved the configuration file was written and readable, and the
daemon rejected it for content:

```
Line 5: unknown global field 'update_config=0'.
Line 5: Invalid configuration line 'update_config=0'.
```

`update_config` is compiled out of this build (`CONFIG_NO_CONFIG_WRITE`). See
[`../wifi-join-boot104-plan/result.md`](../wifi-join-boot104-plan/result.md).

## Scope and candidate

Planned total attempt **105**, budget before attempt **104/150**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring.

Candidate: `images/shim-iosroot-adsp.img` from the `xnu #338` run (commit
`9bef9ee`) plus a local `CNTP_CTL_EL0` patch and `KEEPALIVE=1 CPUS=8
scripts/mkimage.sh`; hashes appended before the boot.

Change versus attempt 104:
- the configuration is `ap_scan=1` (unconditional in `config.c`) instead of
  `update_config=0`;
- the supervisor writes its own copy on every start (`SWEET SHIM: config <path>
  written`) rather than only when the file is missing or empty.

## Decision gates

| Gate | Evidence |
| --- | --- |
| Config | `SWEET SHIM: config /usr/libexec/sweetwpa.conf written`, and no `Line N:` / `Failed to read or parse` afterwards. |
| Interface up | the daemon keeps running past `Initializing interface`; no `Failed to add interface`. |
| Driver | `-D sheng` initialises: the daemon's driver line, or the exact error it prints. |
| Port owned | the daemon connects to the control port; `self-scan-attach` absent. |
| Scans answered | Settings lists hotspots. |
| Open network | `join finished: result=0` + DHCP. |
| WPA2 | `WPA: Key negotiation completed`, `result=0`, DHCP. |
| Stability | No panic. |

## Recovery

`sweetwpa=0` restores `<path>.real` over the loader before launchd starts
(proven on attempt 100).

## Explicit non-claims

No throughput, roaming, PMF/SAE or 6 GHz claim.
