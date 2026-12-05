# Station daemon start path, attempt 101 (#334) — pre-boot criteria

2026-12-05. Frozen before the boot; results go to `result.md`.

## Starting point

Attempt 99 installed the boot shim and the system died with a code signing
**identity** mismatch: the early boot path validates the identity of
`/usr/libexec/launchd_cache_loader`, not only its content. Attempt 100 booted the
same kernel with `sweetwpa=0`, which restored `launchd_cache_loader.real` over the
loader and brought the system back (Settings listed hotspots again). See
[`../wifi-join-boot98-plan/result.md`](../wifi-join-boot98-plan/result.md) and
`logs/ring-wifi-join-boot99-20261205.txt`.

## Scope and candidate

Planned total attempt **101**, budget before attempt **100/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring.

Candidate: `images/shim-iosroot-adsp.img` from run `47512443032` titled
`xnu #334 (workflow_dispatch)`, commit `cc03c2a`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 66,056,192 bytes, SHA-256
  `d5ce7d41b5ea83557fbfade29101bfd4fb3fe1c6494483dfba8417b0ca2e8f0f`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `760e486d53e4194ae7d22637b8d88aa1f5f638b5139ab52086869dec54c1075c`
  (`CNTP_CTL_EL0` once at `0x59e348`; 0 in kernel and image).
- Identity `sweettime=1796469513`; `cpus=8`, KEEPALIVE, `sweetwifi=3
  sweetwifitouch=1 sweetwifinet=1 sweetwifireside=0 sweetwifimhi=30
  sweetwifidrv=6`, `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`, `sweetgpu=0`.
- Payloads: daemon `0xbe120` = 778,528 B; shim `0x10be0` = **68,576 B**, now
  signed with `Identifier=com.apple.launchd_cache_loader` (attempt 99 used the
  ad-hoc default identity, which is what the boot path rejected).

Change versus attempt 99: only the shim's signing identity. The install logic,
the `.real` backup, the supervisor and `sweetwpa=0` are unchanged.

Local gates: `tools/check_xnu_api.py` 0 problems; `tools/test_wifi_wpa_service_host.py`
5 checks; `tools/test_wifi_join_host.py` 14 scenarios; `0308` applies cleanly and
reproduces its target byte-for-byte.

## Decision gates

| Gate | Evidence |
| --- | --- |
| Identity | `sweettime` matches; fresh ring window. |
| Staging | `SWEET WPA: shim backup=0 bytes=72336`, `SWEET WPA: shim installed=0 bytes=68576 path=/usr/libexec/launchd_cache_loader`, `SWEET WPA: installer … staged=1`. |
| Boot unchanged | `exec launchd_cache_loader`, `Sending validated cache to launchd`, `Cache sent to launchd successfully`, SpringBoard up. |
| Daemon started | `exec sweetwpa` (or `wlan0:` driver lines) after the radio is up, with no operator action. |
| Scans answered | Settings lists hotspots, no `self-scan-attach` in the ring. |
| Open network | `join finished: result=0` + DHCP lease. |
| WPA2 | `WPA: Key negotiation completed`, `result=0`, DHCP lease. |
| Stability | No panic; no `SWEET Wi-Fi shim reported a fatal error`. |

## Recovery

If the boot path rejects the identity again, boot the same kernel with
`sweetwpa=0`: the installer copies `launchd_cache_loader.real` back before
launchd starts. Attempt 100 proved that path works.

## Explicit non-claims

No throughput, roaming, PMF/SAE or 6 GHz claim.
