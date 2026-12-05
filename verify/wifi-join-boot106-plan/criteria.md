# Station daemon driver init, attempt 106 (#339) — pre-boot criteria

2026-12-05. Frozen before the boot; results go to `result.md`.

## Starting point

Attempt 105 parsed the configuration (the daemon echoed `ap_scan=1`) and then
failed in `sheng_init()`: it requires the interface name `en0` and the supervisor
was passing `wlan0`, returning NULL with no message. See
[`../wifi-join-boot105-plan/result.md`](../wifi-join-boot105-plan/result.md).

## Scope and candidate

Planned total attempt **106**, budget before attempt **105/150**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring.

Candidate: `images/shim-iosroot-adsp.img` from the `xnu #339` run (commit
`1a3cb1a`) plus a local `CNTP_CTL_EL0` patch and `KEEPALIVE=1 CPUS=8
scripts/mkimage.sh`; hashes appended before the boot.

Change versus attempt 105:
- the supervisor starts the daemon with `-i en0`;
- `sheng_init()` accepts `en0` and `wlan0`, and prints the interface it refuses;
- every silent bail-out in `sheng_init()` now prints its reason;
- the daemon is rebuilt (arm64, minos 16.0, libSystem only, ad-hoc, 778,528 B).

## Decision gates

| Gate | Evidence |
| --- | --- |
| Driver init | no `Failed to initialize driver interface`; the daemon reaches its first control request. |
| Control port | either `NW_CONTROL_INFO` answers (the driver takes the MAC/ciphers from it) or the daemon prints why not (`native control open failed: <errno>`, `native INFO failed: <errno>`, `no cipher list`, `no CCMP`). |
| Port owned | `self-scan-attach` stays absent while the daemon holds the port. |
| Scans answered | Settings lists hotspots. |
| Open network | `join finished: result=0` + DHCP. |
| WPA2 | `WPA: Key negotiation completed`, `result=0`, DHCP. |
| Stability | No panic. |

## Recovery

`sweetwpa=0` restores `<path>.real` over the loader before launchd starts
(proven on attempt 100).

## Explicit non-claims

No throughput, roaming, PMF/SAE or 6 GHz claim.
