# Station daemon diagnosis, attempt 103 (#336) — pre-boot criteria

2026-12-05. Frozen before the boot; results go to `result.md`.

## Starting point

Attempt 102 proved the start path end to end: the shim was accepted and gave
control back (`exec launchd_cache_loader` → `.real`), the loader kept its
launchd port (`Found valid port: 2563 Valid: 1`) and the cache was delivered,
so the system booted normally. The daemon was then exec'd 35 times and exited
within a second every time — and nothing was recorded, because it ran with `-s`
(syslog, which this machine does not keep) while the supervisor's stdout went to
`/dev/null`. With the kernel responder yielding, the port stayed empty and
Settings listed no hotspots.

## Scope and candidate

Planned total attempt **103**, budget before attempt **102/120**. One RAM-only
`fastboot boot` on `2aa26095`/`marble` after identity + HFSX preflight and a
fresh pre-ring.

Candidate: `images/shim-iosroot-adsp.img` from run `47515834520` titled
`xnu #336 (workflow_dispatch)`, commit `0874eb3`, plus a local `CNTP_CTL_EL0`
patch and `KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`.

- Android boot image: 66,056,192 bytes, SHA-256
  `04fd293a108c31d58f2cf8a645d57215b9bf8b17d9f73d1cd7d97b6727fd503a`.
- Patched `out/kernel.wifi.adsp`: 19,767,592 bytes, SHA-256
  `8089a66423e8e65a6da14f1067065f4fb59deb41f0796b399a688bd2bee50d29`
  (`CNTP_CTL_EL0` once at `0x59e348`; 0 in kernel and image).
- Identity `sweettime=1796471990`; `cpus=8`, KEEPALIVE, `sweetwifi=3
  sweetwifitouch=1 sweetwifinet=1 sweetwifireside=0 sweetwifimhi=30
  sweetwifidrv=6`, `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`, `sweetgpu=0`.
- Payloads: daemon 0xbe120 = 778,528 B; shim 0x10d60 = 68,960 B, signed
  `Identifier=com.apple.launchd_cache_loader`.
- Config text: `update_config=0` only (no `ctrl_interface`), so an absent
  `/var/run` cannot end the process.
- Grep: installer marker (`binary/job/config/staged`) once, `sweetwpa.conf`
  twice, `/dev/console` once (inside the shim payload).
- Pre-ring `logs/raw/ring-wifi-join-boot103-pre-20261205.bin` holds
  `sweettime=1796470712` (attempt 102). HFSX preflight read-only: `HX`, `ver=5`,
  `blk=4096`, `total=4194304`, `free=0xa9a44`.

Change versus attempt 102: the daemon's stdout/stderr go to `/dev/console`, it
runs with `-d`, and the configuration no longer asks for a control socket.

## Decision gates

| Gate | Evidence |
| --- | --- |
| Staging | `SWEET WPA: installer … config=0 … staged=1`, `shim installed=0 …`. |
| Boot | `Found valid port: <n> Valid: 1`, `Cache sent to launchd successfully`, SpringBoard up. |
| Daemon speaks | the first `exec sweetwpa` is followed by daemon output on the console — verbosity lines (`Initializing interface`, `wlan0:`), or the exact error that ends it. This is the deliverable of the round even if nothing else works. |
| Port handover | `self-scan-yield` once, no `self-scan-attach`. |
| Scans answered | Settings lists hotspots. |
| Open network | `join finished: result=0` + DHCP. |
| WPA2 | `WPA: Key negotiation completed`, `result=0`, DHCP. |
| Stability | No panic. |

## Recovery

`sweetwpa=0` restores `<path>.real` over the loader before launchd starts
(proven on attempt 100).

## Explicit non-claims

No throughput, roaming, PMF/SAE or 6 GHz claim. This round is diagnostic: if the
daemon still exits, the ring must name the reason.
