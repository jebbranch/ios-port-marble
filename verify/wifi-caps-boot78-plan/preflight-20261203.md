# Wi-Fi capability diagnostic / boot78 — superseded preflight note

**Superseded by [`preflight-20261203-corrected.md`](preflight-20261203-corrected.md).**
The initial note incorrectly examined byte offset 0 of the 4KiB read block.
HFS/HFSX stores its volume header at byte offset **+1024** within that block;
the corrected read contains a valid `HX` header and boot78 was not aborted.

Date: 2026-12-03 (Asia/Taipei). This is an audit trail for the superseded
interpretation only. It must not be used as the current storage decision.

## Identity

- ADB serial: `2aa26095`, state `device`.
- Read-only properties: `ro.product.device=marble`, `ro.product.name=marble`,
  `ro.product.model=PKG110`, `ro.board.platform=taro`,
  `ro.soc.model=SM7475`, `ro.soc.manufacturer=QTI`.
- The device remained in Android. `fastboot devices -l` was not used to switch
  modes after the storage gate failed; its output remained empty.

## Storage gate — failed

Read-only commands used the complete remote root shell to avoid the Android
shell quoting pitfall:

```text
adb -s 2aa26095 exec-out \
  "su -c 'printf start=; cat /sys/class/block/sda33/start; printf size_bytes=; \
  blockdev --getsize64 /dev/block/sda33; printf size_sectors=; \
  cat /sys/class/block/sda33/size'"
```

Observed userdata geometry:

```text
start=24858624
size_bytes=240734154752
size_sectors=470183896
```

The frozen root location is userdata-relative 4KiB block `53529600`
(absolute 4KiB block `0x3603600`). The exact read-only command:

```text
adb -s 2aa26095 exec-out \
  "su -c 'dd if=/dev/block/sda33 bs=4096 skip=53529600 count=1 2>/dev/null'"
```

returned 4096 zero bytes, SHA-256
`ec78293ed7e47b4ba4c714a9977c636fd41b038b710cca45f380781ade86620d`.
It did **not** contain the required HFSX signature `HX`; allocation block size,
total blocks and free blocks therefore cannot be read as valid HFSX metadata.
Neighbor checks were also not a valid HFSX header: block `53529599` was zero
and block `53529601` was all `0xff`. The ring tail at its expected location
remains readable, so this is a location/volume-integrity failure, not evidence
that the device is disconnected.

The previous valid pre-boot HFSX values (boot77) were signature `HX`, allocation
block size 4096, total blocks 4194304 and free blocks 745827. The current zero
header may indicate that the root region is no longer intact or no longer at
the frozen location; the cause is not determined here. Do not repair, rewrite,
or guess a new root offset on the device.

## Preserved current ring (not a boot78 result)

Read-only pull:

```text
SERIAL=2aa26095 bash scripts/pull_logs.sh \
  wifi-caps-boot78-aborted-pre-20261203
```

- Raw: `logs/raw/ring-wifi-caps-boot78-aborted-pre-20261203.bin`, 4,198,400
  bytes, SHA-256
  `e831e90083b33e2bac52153b994a57a2c1ee08eec9df41dda1f9ddbc01f11a87`.
- Decoded: `logs/ring-wifi-caps-boot78-aborted-pre-20261203.txt`, 106,288
  bytes, SHA-256
  `178e32a883e2f34056c412429447025957b8b14154995e866f752403206ec9b6`.
- SWEETLOG v1, capacity 4,194,304, `total=106288`, `seq=52`; it is the
  retained boot77 ring and has `sweettime=1796193033`, not boot78's planned
  `1796204471`. It is preserved only as an abort-time baseline and must not be
  scored as boot78 evidence.

## Decision

Boot78 was **not attempted**. The candidate and frozen criteria remain
unchanged. Before any future boot, resolve the HFSX/root-location discrepancy
through an independently justified, read-only investigation and create a new
preflight/criteria record if the candidate or safety assumptions change. Do
not infer that the root was overwritten, do not write the partition, and do not
consume another boot attempt merely to test the location.
