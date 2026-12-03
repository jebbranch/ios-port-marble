# Wi-Fi keep self-scan control session open + halt bug location (#316) / boot87 — pre-boot criteria

2026-12-03, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **87**, budget before attempt **86/120**. Operator
authorized continuing (`done，刷新了`). Require expected research device serial
(`2aa26095`) and product `marble`, read-only HFSX preflight, and fresh pre-ring
before sending at most one RAM-only `fastboot boot`. No retry,
flash/erase/format/set_active, raw partition writes, GPU probe, association, or
DHCP test.

Candidate:
`images/shim-iosroot-adsp.img` (built from GitHub Actions run `47111129443`,
titled `xnu #316 (workflow_dispatch)`, commit `4ec7bd5` + local CNTP patch +
`scripts/mkimage.sh`).
- Android boot image: 65,200,128 bytes, SHA-256
  `93bc8940a372e603cad9c766fe29d639b059c520ddf4c3660ab92d33671243a6`.
- Raw Actions `kernel.wifi`: 18,913,136 bytes, SHA-256
  `023d080465cf997b49bbb0598a3cf711aa858828a784e1d584b611f14eb1069a`.
- Patched `out/kernel.wifi.adsp`: 18,913,136 bytes, SHA-256
  `6b186360120e617fc5ccdf9179811b434a575a1380614dbf2a221c01aa7912da`
  (`CNTP_CTL_EL0` patched once at `0x4d2348`; 0 occurrences in kernel and payload).
- Payload `out/marble-adsp.payload`: 53,553,568 bytes, SHA-256
  `aaadbbf0b07aa67c795936aa9481597c551cf4779df2e51cbb16dbf2fe620541`.
- Firmware blob `out/adsp2.fwblob` (`SWEETFW1`, 31 entries, 35,215,550 bytes): SHA-256
  `efe9ab898c3c825f4df08bb4dce18b62a55a3d110195148c6a6609f5c24b6bdd`.
- Identity & runtime defaults: `sweettime=1796304218`, `sweetwifi=3`,
  `sweetwifinet=1`, `sweetwifireside=60`, `sweetwifimhi=30`, `sweetwifidrv=6`,
  `sweetwifireset=15`, `sweetreboot=1`, `unentitled_ios_sim_launch=1` once,
  `marble_touch=0`, `sweettouch=0`, `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`,
  `sweethap=0`, `sweetgpu=0`, `cpus=8`, 518-byte cmdline (`<= 590`).

Change versus boot86:
- `sweet_wifi_runtime.c`: keep `self_scan_sess` attached across the 60s
  residency (detaching only on `ctl_attach_op` userspace connect or `stop:`)
  instead of slamming `nw_wifi_control_detach` + `dev_close` + `power(1)`
  immediately after `scan-complete`; capture last `level <= 3` driver message in
  `panic(...)` if `halt()` ever runs.

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` (`recovery`) and `fastboot` before booting.
- Read-only HFSX preflight (`+1024` offset in `/dev/block/sda33` at `skip=53529600`):
  `sig=b'HX'`, `ver=5`, `total_blks=4194304`, `blk_sz=4096`.
- Save fresh pre-ring (`total=56227`, `seq=40`).
- Post-ring must contain a valid SWEETLOG window with `sweettime=1796304218`.

## Device decision gates

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime=1796304218` and fresh ring witnesses appear. |
| Isolation | `embedded=1 admitted=1`, `cfg fw=3 mhi=30s drv=6 net=1 reside=60s`; GPU/ADSP/GLINK disabled. |
| OTA scan & AP discovery | `self-scan-sent`, `scan-complete a=0x1`, discovered `SWEET WIFI AP:` entries (`bss >= 1`), `self-scan-finish a=0`. |
| Sustained 60s residency | `en0 is up`, `wifid` `Apple80211` ioctl sequence continues past `scan-complete` across full 60s, `net-reside-done`. |
| Clean teardown & auto-reset | `transport-stop a=0 b=0x4`, `transport-retained a=0`, `runtime exit errno=0 milestone=5`, clean `PSCI SYSTEM_RESET` (or exact `bug at` location in panic if `halt()` fires). |
