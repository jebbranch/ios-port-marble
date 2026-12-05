# HTTPS in the iOS userland, attempt 107 (#340) — pre-boot criteria

2026-12-05. Frozen before the boot; results go to `result.md`.

## Starting point

Boot 106 joined a real AP and got a DHCP lease, but Safari showed a blank page
with `baidu.com` in the address bar. The ring names the cause:

```
SWEET Sandbox: com.apple.WebKit.Ne privilege 10001 denied
SWEET Sandbox: mDNSResponder privilege 10001 denied
SWEET Sandbox: translationd privilege 10001 denied
```

10001 is `PRIV_NET_PRIVILEGED_SOCKET_DELEGATE`; the sandbox shim grants only
`PRIV_WORK_INTERVAL` and returns EPERM for everything else (logged once per
process). Routes are correct (`default gw 192.168.179.230`), so the link is fine.

## Scope and candidate

Planned total attempt **107**, budget before attempt **106/150**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring.

Candidate: `images/shim-iosroot-adsp.img` from the `xnu #340` run (commit
`dca2035`) plus a local `CNTP_CTL_EL0` patch and `KEEPALIVE=1 CPUS=8
scripts/mkimage.sh`; hashes appended before the boot.

Change versus attempt 106:
- `0309` grants the network privilege family (10000–10017) in
  `sweet_sandbox_priv_grant()` and announces it once
  (`SWEET Sandbox: network privileges granted`); other privileges keep the
  log-once-then-EPERM behaviour.

## Decision gates

| Gate | Evidence |
| --- | --- |
| Grant | `SWEET Sandbox: network privileges granted` appears once. |
| No repeat denial | no `WebKit.Ne privilege 10001 denied` / `mDNSResponder privilege 10001 denied` after the grant. |
| DNS | mDNSResponder starts and stays up (no crash loop), and a resolver query is attempted (ring shows the process alive after the grant). |
| HTTP(S) | Safari renders a page (operator-visible) — this is the deliverable. |
| Link unaffected | the AP stays associated; DHCP lease unchanged. |
| Stability | No panic. |

## Recovery

`sweetwpa=0` restores the loader if staging misbehaves; `0309` is inert on a
kernel that does not reach userland.

## Explicit non-claims

No claim about App Store, captive portals, or certificate pinning inside apps.
