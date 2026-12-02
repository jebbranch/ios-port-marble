# Wi-Fi MSI fallback / boot77 — device preflight

Read-only preflight captured on 2026-12-02, Asia/Taipei. No boot command or
persistent device write was issued.

This file is the historical pre-authorization snapshot. Boot77 was subsequently
authorized and executed once; the current budget is **77/120**. See
[`result.md`](result.md) for execution and post-boot evidence.

## Identity and connection

- `adb devices -l` enumerated the expected serial `$SERIAL`, state `device`, product `marble`.
- Read-only Android properties: hardware SKU `marble`, product SKU `marble`,
  board platform `taro`, SoC `SM7475`, machine name `Marble based on Qualcomm
  Technologies, Inc SM7475`, `soc_id=591`.
- The device is in Android mode. `fastboot devices -l` did not enumerate it;
  no mode-switch command was issued.

## Storage safety

- Read-only `/sys/class/block/sda33/start`: `24858624` sectors.
- Read-only `blockdev --getsize64 /dev/block/sda33`: `240734154752` bytes
  (`470183896` 512-byte sectors).
- Read-only HFS volume-header block read from userdata-relative 4 KiB block
  `53529600`, corresponding to absolute 4 KiB block `0x3603600`.
- Header: signature `HX`, allocation block size `4096`, total blocks
  `4194304`, free blocks `745827`. Geometry matches the frozen boot77
  expectation; no HFS/userdata bytes were written.

## Pre-boot ring

- Captured via `SERIAL=2aa26095 bash scripts/pull_logs.sh
  wifi-boot77-pre-20261202`.
- Raw: [`../../logs/raw/ring-wifi-boot77-pre-20261202.bin`](../../logs/raw/ring-wifi-boot77-pre-20261202.bin),
  4,198,400 bytes, SWEETLOG v1, `total=11470`, `seq=2`, SHA-256
  `614f1e654a276e14171f764b6089567be099ce1e60d59aeae0011911ca678938`.
- Decoded: [`../../logs/ring-wifi-boot77-pre-20261202.txt`](../../logs/ring-wifi-boot77-pre-20261202.txt),
  11,470 bytes, SHA-256
  `27e78cc2d015f50cdad23b8965b024df38301633e1f21a726f671da7562f8a4f`.
- This is the same retained early ring as boot76: no `sweettime=1796193033`,
  no `msi-cap`, no PCIe stage 3, no SMMU or BHI/BHIE witness. It is only a
  pre-boot baseline and provides no boot77 success evidence.

## Result

Read-only identity and HFSX geometry checks passed. The pre-boot ring is
preserved. Device remains in Android; the operator's connection confirmation
was received, but an explicit go-ahead for this one boot77 attempt is still
pending under the frozen criteria. No boot attempt was made; budget remains
**76/120**.
