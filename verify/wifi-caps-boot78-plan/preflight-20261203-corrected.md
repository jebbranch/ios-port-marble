# Wi-Fi capability diagnostic / boot78 — corrected preflight

Date: 2026-12-03 (Asia/Taipei). The operator explicitly authorized boot78
(`连了，可以开机`). This corrected preflight passes the frozen read-only gates;
the boot command has not yet been sent. Budget before this attempt remains
**77/120**.

## Identity and mode

- ADB serial: `2aa26095`, state `device` before mode switch.
- Read-only properties: `ro.product.device=marble`, `ro.product.name=marble`,
  `ro.product.model=PKG110`, `ro.board.platform=taro`,
  `ro.soc.model=SM7475`, `ro.soc.manufacturer=QTI`.
- After the read-only preflight, `adb -s 2aa26095 reboot bootloader` was issued
  to perform the approved fastboot identity check. Fastboot enumerated serial
  `2aa26095`, product `marble`, max-download-size `805306368`. No image has
  been sent yet.

## Storage safety

The complete remote root shell was used for all raw reads:

```text
adb -s 2aa26095 exec-out \
  "su -c 'dd if=/dev/block/sda33 bs=4096 skip=53529600 count=1 2>/dev/null'"
```

The raw userdata geometry is unchanged:

```text
start=24858624 sectors
size_bytes=240734154752
size_sectors=470183896
```

The HFS/HFSX volume header is at **byte offset +1024 inside the 4KiB read
block** (the same offset used by `tools/install_marble_audio.py`), not at the
first byte of the block. Correctly parsed values:

```text
signature=HX
file_count=196586
folder_count=148222
allocation_block_size=4096
total_blocks=4194304
free_blocks=744539
```

The 4KiB containing the header has SHA-256
`ec78293ed7e47b4ba4c714a9977c636fd41b038b710cca45f380781ade86620d`; the
512-byte parsed header at offset +1024 has SHA-256
`e337434de70237d7e089a769827c24041917f04b874e48c903fc6895555f9baf`.
The geometry fits the partition: `53529600 + 4194304 < 58772987` 4KiB
blocks. Storage safety **passes**. The earlier `preflight-20261203.md` note
was a parser-offset false alarm and is explicitly superseded.

## Fresh pre-ring

```text
SERIAL=2aa26095 bash scripts/pull_logs.sh \
  wifi-caps-boot78-pre-20261203-corrected
```

- Raw: `logs/raw/ring-wifi-caps-boot78-pre-20261203-corrected.bin`, 4,198,400
  bytes, SHA-256
  `e831e90083b33e2bac52153b994a57a2c1ee08eec9df41dda1f9ddbc01f11a87`.
- Decoded: `logs/ring-wifi-caps-boot78-pre-20261203-corrected.txt`, 106,288
  bytes, SHA-256
  `178e32a883e2f34056c412429447025957b8b14154995e866f752403206ec9b6`.
- SWEETLOG v1, capacity 4,194,304, `total=106288`, `seq=52`. This is a
  fresh pre-attempt snapshot; its contents carry boot77 identity
  `sweettime=1796193033`, as expected before boot78, and no boot78 result is
  inferred from it.

## Candidate and release gates

Candidate remains the frozen local image:

```text
/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-caps-boot78-candidate-20261202/wifi-0303-msi-boot78.img
bytes=65122304
sha256=79517abdd6e99804e8f411a6f30ffa2c087dea7fae508b0357f7d3ae8211ddad
sweettime=1796204471
cmdline=435/590 bytes
```

The exact `unentitled_ios_sim_launch=1` key is present once; the misspelled
key is absent; GPU probe level is zero; the image has not been pushed or
booted. The independent criteria remain frozen in `criteria.md`.

## Decision

All corrected pre-boot gates pass. One `fastboot boot` is now authorized by the
operator and may be sent using the candidate above. No retry is allowed. The
post-boot ring must match `sweettime=1796204471` before scoring; if the device
hangs, stop and ask the operator to hold the power button.
