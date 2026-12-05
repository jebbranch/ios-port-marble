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

Candidate: `images/shim-iosroot-adsp.img` from run `47520044415` titled
`xnu #338 (workflow_dispatch)`, commit `9bef9ee`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 66,056,192 bytes, SHA-256
  `43b8ced21a552958cee592823541a24d2cc3857fa9f75d743841419524da8979`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `c61c32b8f12c824b420daa3e3880846f2e92eb6ff5b5e025a9b07baf6679d7b1`
  (`CNTP_CTL_EL0` once at `0x59e348`; 0 in kernel and image).
- Identity `sweettime=1796475020`; `cpus=8`, KEEPALIVE.
- Config text in the kernel: `# Network management is done by the control
  frontend.\nap_scan=1\n` (`ap_scan=1` twice: kernel copy and shim copy).
- Grep: `SWEET SHIM: config %s written` once, `SWEET WPA: config readback=…`
  once.
- Pre-ring `logs/raw/ring-wifi-join-boot105-pre-20261205.bin` holds
  `sweettime=1796473577` (attempt 104). HFSX preflight read-only: `HX`, `ver=5`,
  `blk=4096`, `total=4194304`, `free=0xa9272`.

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
