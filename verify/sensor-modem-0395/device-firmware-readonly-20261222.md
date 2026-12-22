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

No `modemst1`, `modemst2`, `fsg`, or `persist` bytes were copied. Their
partition symlinks were only listed read-only.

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
