# Wi-Fi + touchscreen coexistence + UI-initiated scan (#317) / boot88 — pre-boot criteria

2026-12-03, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **88**, budget before attempt **87/120**. Operator
authorized touch + Wi-Fi coexistence interactive test in keepalive mode (`常驻`).
Require expected research device serial (`2aa26095`) and product `marble`,
read-only HFSX preflight, and fresh pre-ring before sending at most one RAM-only
`fastboot boot`. No retry, flash/erase/format/set_active, raw partition writes,
GPU probe, or DHCP test.

Candidate:
`images/shim-iosroot-adsp.img` (built from GitHub Actions run `47118569223`,
titled `xnu #317 (workflow_dispatch)`, commit `3e78d6d` + local CNTP patch +
`KEEPALIVE=1 CPUS=8 scripts/mkimage.sh`).
- Android boot image: 65,200,128 bytes, SHA-256
  `d822796a46b6ae559698fe49bd191b9c1a00ecc2a114ecdfdae88332576678aa`.
- Raw Actions `kernel.wifi`: 18,913,304 bytes, SHA-256
  `d77ce1df3c8a045a4e0edce072c35dd3583b10fc4b7a66c721eb854258c279b8`.
- Patched `out/kernel.wifi.adsp`: 18,913,304 bytes, SHA-256
  `e9906768a5e9555ead9f2b8ea29a070b85995f827fa38be7c4457a64e2f4dbce`
  (`CNTP_CTL_EL0` patched once at `0x4d2348`; 0 occurrences in kernel, payload,
  and boot image).
- Payload `out/marble-adsp.payload`: 53,553,744 bytes, SHA-256
  `8c841176051b92f526b5a87bbad6192ecfb9006eb4f2198d8aec7a3b365ed6c7`.
- Firmware blob `out/adsp2.fwblob` (`SWEETFW1`, 31 entries, 35,215,550 bytes): SHA-256
  `efe9ab898c3c825f4df08bb4dce18b62a55a3d110195148c6a6609f5c24b6bdd`.
- Identity & runtime config: `sweettime=1796306941`, `sweetwifi=3`,
  `sweetwifitouch=1`, `sweetwifinet=1`, `sweetwifireside=0` (keepalive),
  `sweetwifimhi=30`, `sweetwifidrv=6`, `marble_touch=1`, `sweettouch=0`,
  `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`, `sweethap=0`, `sweetgpu=0`,
  `cpus=8`, `KEEPALIVE=1` (no `sweetreboot=1`), 502-byte cmdline (`<= 590`).

Change versus boot87:
- `0303-sweet-wifi-runtime-boot-hook.patch`: allow `marble_touch=1` in
  `sw_wifi_isolated()` when `sweetwifitouch=1`; expose `sweet_wifi_rpmh_settled()`
  set immediately after `sw_wifi_power()` finishes `APPS RSC TCS0` voting.
- `0305-sweet-wifi-touch-coexist.patch`: when `sweetwifi=3 && sweetwifitouch=1`,
  `marble_touch` waits for `sweet_wifi_rpmh_settled()` (up to 10s) before
  enabling `ldoc2`/`ldoc9` via RPMh.
- `sweet_wifi_runtime.c`: route `net_ops.scan` (`kScanReq` / `kScanReqMultiple`
  from `wifid`) to live `NW_CONTROL_SCAN` while `self_scan_sess` is active.

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` (`device`) and `fastboot` before booting.
- Read-only HFSX preflight (`+1024` offset in `/dev/block/sda33` at `bs=4096 skip=53529600`):
  `sig=b'HX'`, `ver=5`, `files=196728`, `folders=148251`, `total_blks=4194304`,
  `blk_sz=4096`, `free_blks=731500`.
- Save fresh pre-ring (`logs/raw/ring-wifi-touch-boot88-pre-20261203.bin`,
  `total=117372`, `seq=86`).
- Post-ring (pulled after user interaction + reboot back to Android/recovery)
  must contain a valid `SWEETLOG` window with `sweettime=1796306941`.

## Device decision gates

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime=1796306941` and fresh ring witnesses appear in post-ring. |
| Coexistence (RPMh / TCS0) | `embedded=1 admitted=1`, `SWEET MARBLE TOUCH: wifi rpmh settled=1 waited=...`, `ldoc2 err=0`, `ldoc9 err=0`, `SWEET WIFI: endpoint ...`, no TCS0 busy/poison error, touchscreen responds in iOS UI. |
| Wi-Fi + UI scan | `en0 is up`, `SWEET WIFI AP:` discovered, Settings -> Wi-Fi triggers `kScanReq` -> `self-scan-ui-sent` (or live `scan result` lines returned to `wifid`) and operator confirms visible hotspots or reports UI behavior. |
| Stability (keepalive) | No kernel panic during boot or interactive Settings -> Wi-Fi session until manual reboot. |
