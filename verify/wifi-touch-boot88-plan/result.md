# Wi-Fi + touchscreen coexistence + UI-initiated scan (#317) / boot88 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `4aa3c2d`. Criteria were not edited after boot.

## Decision

**Coexistence PASSED (Wi-Fi `en0` + OTA AP discovery + `marble_touch` touchscreen
all worked together without TCS0 contention or kernel panic in `KEEPALIVE=1`);
UI Wi-Fi activation BLOCKED in iOS 16 userspace (operator reported userspace
does not recognize Wi-Fi firmware / settings failed to drive UI scan).**

1. **Coexistence & Wi-Fi bring-up**:
   - Line 942 `SWEET WIFI NET: en0 is up mac=00:03:7f:12:24:fd caps=0`
   - Line 944 `SWEET WIFI RUNTIME: self-scan-attach a=0x1 b=0`
   - Line 964 `SWEET WIFI RUNTIME: self-scan-sent a=0x2 b=0`
   - Line 1230 `SWEET WIFI RUNTIME: self-scan-finish a=0 b=0x1` (`status=0`, `scans=1`)
   - Line 1231 `SWEET WIFI RUNTIME: scan-complete a=0x1 b=0x1`
   - Line 1232 `SWEET WIFI AP: 2e:bb:ac:af:cb:07 ch=6 rssi=-33 ssid=CMCC-EDU`
   - Line 1422 `SWEET MARBLE TOUCH: wifi rpmh settled=1 waited=0ms`
   - Line 1429 `SWEET MARBLE TOUCH: ldoc2 err=0`
   - Line 1436 `SWEET MARBLE TOUCH: ldoc9 err=0`
   - Lines 1446–1453 `BERLIN` `9916R` touch IC probed, `polling IRQ gpio21`, and
     live user touch events (`SWEET HID: touch 0 down/up ...`) delivered smoothly
     through SpringBoard & Settings with zero TCS0 errors and zero panics.
2. **Userspace gap observed in `boot88`**:
   - `wifid` issued `157` `Apple80211` ioctls (`req 1..157`), including
     `IO80211Interface uc type 0 refused (ioctl path)` (`x4`), `type 383 set`
     (`len 4104 -> 102`, `9+` times), `type 365 set` (`-> 102`), `type 207 get`
     (`len 10016 -> 102`), `type 115 get` (`-> 102`), `type 25 set` (`-> 102`),
     `type 423 get` (`-> 102`), and `type 19 get` (`kPower`), plus `if_ioctl
     c0206944` (`SIOCGIFDEVMTU`).
   - `wifid` never issued `kScanReq` (`type 10`), `kScanReqMultiple` (`type 86`),
     or `kPower` set (`type 19 set`), so `self-scan-ui-sent` never fired.
   - `Preferences[281]` also hit one `NSAppleMusicUsageDescription` crash at line
     2649 before relaunching at line 2670 (`exec Preferences`).
   - Operator confirmed user-space did not recognize Wi-Fi firmware / requires
     userspace integration work, then manually rebooted to `recovery`.

Budget after this attempt is **88/120**.

## Execution, preflight, and identity

- Android HFSX preflight (`2aa26095`, `ro.product.device=marble`):
  - `userdata` (`/dev/block/sda33`): `start=24858624`, `size=470183896` sectors.
  - HFSX read-only header at `bs=4096 skip=53529600` (`+1024` byte offset):
    `sig=b'HX'`, `ver=5`, `files=196728`, `folders=148251`,
    `blk_sz=4096`, `total_blks=4194304`, `free_blks=731500`;
    4KiB SHA-256 `06a61b5ee3dcca71a8dc5612c73967c5227fe93d165d6f06b534d7c83b369e3`,
    VH 512B SHA-256 `859e906d689b8958e36b71e41514d376467e628a365b33bacd4b7d2a0554be64`.
  - Pre-ring: `logs/raw/ring-wifi-touch-boot88-pre-20261203.bin`
    (`2a6ae4166779138395b4b9413bc7bc69945c40ff53c89ae6b6aa528ae2c93b42`, `4,198,400` bytes),
    `logs/ring-wifi-touch-boot88-pre-20261203.txt` (`total=117372`, `seq=86`).
- Fastboot identity & boot:
  - `product: marble`, `max-download-size: 805306368`.
  - `Sending 'boot.img' (63672 KB) OKAY [1.507s]`, `Booting OKAY [0.109s]`.
- Post-boot raw ring (`2aa26095` in `recovery`):
  [`../../logs/raw/ring-wifi-touch-boot88-20261203.bin`](../../logs/raw/ring-wifi-touch-boot88-20261203.bin),
  `4,198,400` bytes, SHA-256 `9b6388c4ea912b5fc9743e5188571931267bc9bc6f99e633ddd94e1b42ec40e0`.
  `SWEETLOG` v1, `total=146192`, `seq=120`.
- Decoded ring: [`../../logs/ring-wifi-touch-boot88-20261203.txt`](../../logs/ring-wifi-touch-boot88-20261203.txt),
  `146,192` bytes, SHA-256 `a212dedddbd285b24553f8b5234f2b8f62bf6558f471fc3b66e55d133a860500`.
  Matches `sweettime=1796306941`.

## Frozen gate assessment

| Gate | Outcome | Evidence |
| --- | --- | --- |
| Identity | Passed | `sweettime=1796306941`, new `total=146192`, `seq=120`. |
| Coexistence (RPMh / TCS0) | Passed | `wifi rpmh settled=1 waited=0ms`, `ldoc2 err=0`, `ldoc9 err=0`, `BERLIN 9916R`, live touch HID input, zero TCS0 contention. |
| Wi-Fi + UI scan | Partial (kernel OTA scan passed; UI scan not reached) | `en0 is up`, `CMCC-EDU` scanned in kernel, `wifid` sent 157 ioctls with `EOPNOTSUPP (102)` on `383`/`365`/`207`/`115`/`25`/`423` + `uc type 0 refused`, never issued `kScanReq`. |
| Stability (keepalive) | Passed | Zero kernel panics across interactive UI session until manual reboot to recovery. |
