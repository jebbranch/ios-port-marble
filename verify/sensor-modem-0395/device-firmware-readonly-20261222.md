# Device-side modem firmware read-only extraction — 2026-12-22

The device (`2aa26095`) was already running Android and had root shell access.
Only read operations were used. No fastboot command, partition write, erase,
format, remount, or boot was performed.

## Source and external artifact directory

Source mount:

```text
/vendor/firmware_mnt/image
```

Read-only copies and packed analysis artifacts are outside the repository at:

```text
/Volumes/数据盘/marble-modem-readonly-B1cg77/
```

The copied set contains:

- `modem.mdt` and every required `modem.bNN` piece;
- `ipa_fws.mdt` and `ipa_fws.b00`–`b04`;
- `slpi2.mdt` and every required `slpi2.bNN` piece;
- `modemr.jsn`;
- `fw_ipa_gsi_3.0_w.elf`.

Under the updated read-only-only policy, raw copies of `modemst1`, `modemst2`,
`fsg`, and `persist` were also taken into the same external directory for
format inspection. They were never mounted or modified, and none of their
bytes are tracked, documented inline, or uploaded to any artifact.

The partition sizes and SHA-256 values are:

```text
modemst1  8 MiB   81cffe7d19275181ff8e2da1c4f88165a502a94020ddbcc3a8cbb4ad5fe92576
modemst2  8 MiB   afb81d0ba067761ec04ee71d15caf568ac6cc3cbafa302949a3caf43195c8da5
fsg       8 MiB   3eb14375883d5aa9cc6ab68b46477b72282c650c4576471bf1b46421df6065e0
persist  32 MiB   2ec010f4fc3e171b12f0c5816321b09c1605dff9a5cdd1298a3b1cda0f0157b8
```

The first blocks identify the Qualcomm EFS containers as `IMGEFS1`, `IMGEFS2`
and `IMGEFSG`; `persist` is an ext4 filesystem image. Host ext4 inspection
utilities were unavailable, so no filesystem repair or journal replay was
attempted.

## MDT/MBN validation

The `.mdt` program headers were checked against the device `.bNN` files. Every
non-zero program-header file size has a matching piece with exactly the same
byte count. The pieces were then packed at their ELF `file_offset` values into
temporary `.mbn` files and parsed by the repository's 0399 MDT codec under
ASan/UBSan.

```text
modem.mbn
  packed bytes: 109151400
  ELF32, phnum=32, hash segment=31
  relocatable=1, metadata=6364
  load span=0x13200000
  address range=0x8bc00000..0x9ee00000
  SHA-256=6331d11ac387d2d3d472278768227dba8e187459642ee1f735a7334f72504bc0

ipa_fws.mbn
  packed bytes: 40856
  ELF32, phnum=5, hash segment=4
  relocatable=1, metadata=4204
  load span=0x9000
  address range=0x0..0x8568
  SHA-256=11b5090f29c5066f06a16563755ba7fbff8b305a41cd1731fd5f83db01c445ed

slpi2.mbn
  packed bytes: 7385896
  ELF32, phnum=24, hash segment=23
  relocatable=1, metadata=5724
  load span=0x1900000
  address range=0x88000000..0x89900000
  SHA-256=423a7918f14931ae48ec77c7aeb9a5e3bff449a00bbf8bdfc5e9489b5e0f374a
```

The SLPI range exactly matches the saved live-FDT `slpi_region@88000000`, and
the MPSS range exactly matches `mpss_region@8bc00000` (306 MiB). The device's
`fw_ipa_gsi_3.0_w.elf` is byte-identical to the packed `ipa_fws.mbn` artifact.

## Modem configuration catalog

The same read-only Android inspection found `/data/vendor/modem_config`. The
active hardware catalog selection is:

```text
mcfg_hw/generic/common/Waipio/STANDALONE/LA/DSDS/mcfg_hw.mbn
```

The software catalog contains 346 candidate `mcfg_sw` entries. Their catalog
paths were inspected read-only; the full operator-specific MCFG binaries were
not copied because they are not needed to validate the MPSS MDT layout and
would unnecessarily widen the private-data extraction set.

## Android runtime cross-check

The same Android session was used only for read-only runtime observation. It
shows that this physical unit's stock Android path has an active modem stack:

```text
ro.baseband = msm
gsm.version.baseband = MPSS.DE.2.0.c1-CN-Mar  4 2025-08:10:06
persist.radio.modem_build_datetime = Mar 4 2025 08:10:06
persist.radio.multisim.config = dsds
persist.radio.mbn_hw_sub0 = DSDS-LA-Waipio
```

The process list contains `qcrilNrd`, `qmipriod`, `imsdaemon`, `modemManager`,
`netmgrd`, `rmt_storage` and the modem GLINK worker. Read-only `dumpsys
telephony.registry` reports LTE voice/data registration as `IN_SERVICE` for a
physical SIM path during the sample. Kernel logs also show `rmt_storage`
servicing a modem filesystem request.

The live Android remoteproc contract is also visible read-only:

```text
remoteproc2 / 4080000.remoteproc-mss
  compatible: qcom,cape-modem-pas
  memory-region: <0x9d 0x9e>
  qcom,smem-states: <0xa0 0>
  state=running firmware=modem.mdt

remoteproc3 / 2400000.remoteproc-slpi
  compatible: qcom,waipio-slpi-pas
  memory-region: <0xb1>
  qcom,smem-states: <0xb3 0>
  state=running firmware=slpi2.mdt
```

This gives us the Android-side resource contract to compare against XNU's
0396 PAS/SMC path. It still does not authorize running that lifecycle from
XNU; the comparison must first establish the exact SCM argument convention and
metadata ownership handoff.

This is not a PAS call result for XNU, but it changes the interpretation of the
0396 `PAS 4: x0=0, x1=0` observation: the modem hardware/firmware is demonstrably
active under Android, so the next investigation should compare the Android
vendor PAS/remoteproc/SCM contract with the XNU 0396 query context. It still
does not authorize calling PAS init/auth from XNU or borrowing the CVP carveout.

## Decision

This closes the **MPSS input availability** gate for offline analysis: the
device supplies a coherent modem MDT/segment set and IPA firmware. It does not
close the two runtime gates:

1. PAS 4 still returned `x0=0, x1=0, supported=0` on the identity-matched
   0396 read-only query;
2. the XNU-owned, disjoint low-PA metadata/RMTFS ownership handoff is still not
   proven. The FoXLinne scratch address `0x9ee00000` remains inside the local
   CVP no-map carveout and is not admissible by itself.

The packed artifacts are private device-derived data and are intentionally not
tracked or uploaded.
