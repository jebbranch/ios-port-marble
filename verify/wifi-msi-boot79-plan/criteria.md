# Wi-Fi 32-bit MSI + RAMDisk firmware / boot79 — pre-boot criteria

2026-12-03, Asia/Taipei. Freeze in a local commit before any device boot;
record execution/results separately and never revise these criteria afterward.

## Scope and candidate

Planned total attempt **79**, budget before attempt **78/120**. This file is
preparation, not authorization. Require an explicit operator go-ahead for this
new attempt, expected research device serial (`2aa26095`) and product
`marble`, and a fresh read-only storage/ring preflight. At most one RAM-only
`fastboot boot` via `scripts/boot_one.sh`; no retry, flash/erase/format/set_active,
raw partition writes, GPU probe, scan, association or DHCP test. If hung, stop
and ask the operator to hold the power button.

Candidate:
`images/shim-iosroot-adsp.img` (built from GitHub Actions run `47030393475` +
local `scripts/fetch_wifi_kernel.sh 47030393475` + `scripts/mkimage.sh`).
- Android boot image: 65,122,304 bytes, SHA-256
  `f704ac4b680469a5a08a590a886bd5f0c135a750cc23e15eca4e7379d2064537`.
- Raw Actions `kernel.wifi`: SHA-256
  `e0ac65201bd6128ad5564661a21aed1984d89bf21b815e3a1696444aab4c9c8f`.
- Patched `out/kernel.wifi.adsp`: SHA-256
  `0af8e5a89a02ca4fdbfdab1a3c1141becbbb8bf7ec44f55d1b15760754115951`
  (`CNTP_CTL_EL0` patched once at `0x4ce348`; 0 occurrences in kernel and payload).
- Payload `out/marble-adsp.payload`: 53,474,928 bytes, SHA-256
  `2e253f1045be04053ebaf25cd03d3fa6fd11b1725743477a7237a59d8b81ed8a`.
- Firmware blob `out/adsp2.fwblob` (`SWEETFW1`, 31 entries, 35,215,550 bytes,
  including WCN6855 `amss.bin` 4,988,928 B / `board-2.bin` 7,237,392 B /
  `m3.bin` 266,684 B / `regdb.bin` 24,310 B): SHA-256
  `efe9ab898c3c825f4df08bb4dce18b62a55a3d110195148c6a6609f5c24b6bdd`.
- Identity: `sweettime=1796271084`, `sweetwifi=3`, 435-byte cmdline (`<= 590`),
  `unentitled_ios_sim_launch=1` once, `marble_touch=0`, `sweettouch=0`,
  `sweetadsp=0`, `sweetbatt=0`, `sweetglink=0`, `sweethap=0`, `sweetgpu=0`,
  `cpus=8`.

Changes versus boot78:
1. Removed the artificial `!(v & (1u << 23))` (`msi-32bit`) refusal in
   `sweet_wifi_runtime.c` `capabilities()` so 32-bit MSI (`0x010a7005`) is
   accepted alongside 64-bit MSI (`SWEET WIFI CAPS: cfg-write-mismatch` logging
   retained on readback mismatches).
2. Moved WCN6855 firmware out of kernel `.incbin` into RAMDisk `SWEETFW1`
   (`sweet_wifi_firmware.c`) so GitHub Actions `wifi` builds stay free of
   proprietary firmware blobs while local `mkimage.sh` packs `SWEETFW1`.

## Preflight and identity gates

- Confirm `2aa26095` / `marble` in `adb` and again in `fastboot` before booting.
- Read-only HFSX preflight (`+1024` offset in 4KiB block) on `userdata`: verify
  signature `HX` and geometry match prior baseline without modifying partitions.
- Save a fresh pre-ring before rebooting (`boot78` ended at `total=104660`,
  `seq=58`).
- Post-ring must contain a valid SWEETLOG window with `sweettime=1796271084`.

## Device decision gates

| Gate | Required evidence / decision |
| --- | --- |
| Identity | Passed iff `sweettime=1796271084` and fresh `seq`/markers appear in post-ring. |
| Isolation | `embedded=1 admitted=1`; touch/audio/ADSP/GLINK/GPU disabled; no GPU/GMU activity. |
| Endpoint | PCIe stage 3 line: `id=0x110317cb`, `subsystem=0x10817cb` (or `0x010817cb`), raw BAR `0x60400004`, bytes `0x200000`, `soc=0x400c1211`, `sub=0x1016d0e1`; masked `map-pcie a=0x60400000 b=0x200000`. Note raw BAR `0x60400004` vs masked `0x60400000` distinction. |
| MSI capability | No `reject=msi-32bit`; expect `SWEET WIFI RUNTIME: msi-cap ... mmc=5` (offset `0x50`) and progression past `capabilities()` without `cfg-write-mismatch`. |
| SMMU / DMA | `map-smmu` on CB74 (`0x1c01` -> `0xa0000000`) configured before BME; `IOMallocContiguous` arena + RAMDisk `SWEETFW1` firmware load; BHI/BHIE transfer progression and `firmware-and-stack-ready` (or exact first post-MSI fault/errno witness). |
| Completion / stability | Record runtime exit errno/milestone and userland/panic observations separately (`transport-stop a=0` / panic-free window if reached). |
