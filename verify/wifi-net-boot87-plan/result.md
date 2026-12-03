# Wi-Fi keep self-scan control session open + halt bug location (#316) / boot87 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `3883d14`. Criteria were not edited after boot.

## Decision

**PASSED (`errno=0 milestone=5`, clean 60s residency, real OTA AP scan, clean
`PSCI SYSTEM_RESET` back to Android).**

1. **Real over-the-air AP scan + sustained 60s residency**:
   - Line 87 `SWEET MARK: wifi net v1 en0 io80211 ctl`
   - Line 385 `SWEET WIFI NET: ctl endpoint registered: org.unixnu.wifi.control`
   - Line 896 `SWEET WIFI RUNTIME: firmware-and-stack-ready a=0x4 b=0x2d`
   - Line 898 `SWEET WIFI NET: en0 is up mac=00:03:7f:12:c9:15 caps=0`
   - Line 899 `SWEET WIFI RUNTIME: net-if-up a=0xc915 b=0x66`
   - Line 900 `SWEET WIFI RUNTIME: self-scan-attach a=0x1 b=0`
   - Line 920 `SWEET WIFI RUNTIME: self-scan-sent a=0x2 b=0`
   - Line 951 `SWEET WIFI NET: network stack opened type 0`
   - Line 1225 `SWEET WIFI RUNTIME: self-scan-finish a=0 b=0x1` (`status=0`, `scans=1`)
   - Line 1226 `SWEET WIFI RUNTIME: scan-complete a=0x1 b=0x1`
   - Line 1227 `SWEET WIFI AP: 64:db:8b:ec:bd:69 ch=1 rssi=-60 ssid=NVRE17289249`
   - iOS `wifid` issued **149 `Apple80211` ioctl requests** across the full 60s
     window without any panic (`req 1..149`).
   - Line 2128 `SWEET WIFI RUNTIME: net-reside-done a=0x1 b=0x1` (`scans=1`, `bss=1`)
2. **Clean teardown & auto-reset**:
   - Line 2129 `SWEET WIFI RUNTIME: transport-stop a=0 b=0x4`
   - Line 2150 `SWEET WIFI RUNTIME: transport-retained a=0 b=0x6`
   - Line 2151 `SWEET WIFI: runtime exit errno=0 milestone=5`
   - Line 2174 `SWEET WIFI: PSCI SYSTEM_RESET` → clean Android return (`adb state: device`).

Budget after this attempt is **87/120**.

## Execution, preflight, and identity

- Recovery HFSX preflight (`2aa26095`, `ro.product.device=marble`):
  - `userdata` (`/dev/block/sda33`): `start=24858624`, `size=470183896` sectors.
  - HFSX read-only header at `skip=53529600` (`+1024` byte offset):
    `sig=b'HX'`, `ver=5`, `files=196673`, `folders=148240`,
    `blk_sz=4096`, `total_blks=4194304`, `free_blks=749889`;
    4KiB SHA-256 `6508c405520de68c05bc4b50a64b433c9af49376251c077c9c71cc82e402680e`,
    VH 512B SHA-256 `6af744c4b54653ea65c1ab0c61f16db29cff6d051d5f21d68a4364a8ff35eed4`.
  - Pre-ring: `logs/raw/ring-wifi-net-boot87-pre-20261203.bin`
    (`1e5e34c1311abce0b2303573c9ad27514e441457f30a01d45e0f798e090cef59`, `4,198,400` bytes),
    `logs/ring-wifi-net-boot87-pre-20261203.txt` (`total=56227`, `seq=40`).
- Fastboot identity & boot:
  - `product: marble`, `max-download-size: 805306368`.
  - `Sending 'boot.img' (63672 KB) OKAY [1.508s]`, `Booting OKAY [0.107s]`.
- Post-boot raw ring: [`../../logs/raw/ring-wifi-net-boot87-20261203.bin`](../../logs/raw/ring-wifi-net-boot87-20261203.bin),
  `4,198,400` bytes, SHA-256 `2a6ae4166779138395b4b9413bc7bc69945c40ff53c89ae6b6aa528ae2c93b42`.
  `SWEETLOG` v1, `total=117372`, `seq=86`.
- Decoded ring: [`../../logs/ring-wifi-net-boot87-20261203.txt`](../../logs/ring-wifi-net-boot87-20261203.txt),
  `117,372` bytes, SHA-256 `6fadde619e3717128d1109bf33b45e88928e64a57b9995690b33771081fd5412`.
  Matches `sweettime=1796304218`. Device auto-rebooted cleanly to Android (`adb state: device`).

## Frozen gate assessment

| Gate | Outcome | Evidence |
| --- | --- | --- |
| Identity | Passed | `sweettime=1796304218`, new `total=117372`, `seq=86`. |
| Isolation | Passed | `embedded=1 admitted=1`, `cfg fw=3 mhi=30s drv=6 net=1 reside=60s`; GPU/ADSP/GLINK disabled. |
| OTA scan & AP discovery | Passed | `self-scan-sent a=0x2 b=0`, `self-scan-finish a=0 b=0x1`, `scan-complete a=0x1 b=0x1`, `SWEET WIFI AP: 64:db:8b:ec:bd:69 ch=1 rssi=-60 ssid=NVRE17289249`. |
| Sustained 60s residency | Passed | `en0 is up mac=00:03:7f:12:c9:15`, 149 `Apple80211` `wifid` ioctls across 60s, `net-reside-done a=0x1 b=0x1`. |
| Clean teardown & auto-reset | Passed | `transport-stop a=0 b=0x4`, `transport-retained a=0 b=0x6`, `runtime exit errno=0 milestone=5`, `PSCI SYSTEM_RESET`. |
