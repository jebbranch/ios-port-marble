# 0404 PAS-init-only MPSS probe candidate

This is an offline candidate definition. It has not been booted.

## Why this probe exists

Android on the same physical unit has `remoteproc2` (`qcom,cape-modem-pas`) in
`state=running` with `firmware=modem.mdt`, while the 0396 XNU read-only query
reported PAS 4 `x0=0,x1=0`. Android's `qcom_q6v5_pas` path checks SCM
availability and proceeds through PAS lifecycle calls; it does not gate the
remoteproc on the boolean `PAS_IS_SUPPORTED` result in the same way as 0396.
0404 therefore isolates the next question without loading MPSS segments:

1. parse `modem.mdt` and locate its hash piece in the RAMDisk blob;
2. copy only the 6,364-byte metadata (`ELF header + hash`) to a fixed low-PA
   candidate `0xf5000000`;
3. call standard SMC64 `PAS_INIT_IMAGE` for PAS ID 4 with arginfo `0x82`;
4. record `x0/x1/x2` and immediately call standard SMC64 `PAS_SHUTDOWN` if
   init succeeded.

It deliberately does **not** call `PAS_MEM_SETUP`, copy MPSS load segments,
authenticate, reset, map SMEM/RMTFS, ring IPCC or start GLINK/QRTR.

## Ownership basis

Android read-only CMA debugfs reports the live default CMA at:

```text
base_pfn=1003520
base=0xf5000000
size=0x02000000 (32 MiB)
used=3868 pages
maxchunk=4224 pages
```

The XNU boot ADT manages contiguous high DRAM beginning at `0x840000000`, so
`0xf5000000..0xf7000000` is outside the XNU VM physical aperture. 0404 uses
only a 0x2000-byte metadata prefix at that candidate base and maps it through
the existing bounded physical-window helper. This is a candidate ownership
contract, not yet a device proof; the one boot must confirm whether TZ accepts
the metadata and whether the window behaves as expected.

## Local validation

- Device `modem.mdt` + all `.bNN` pieces packed and parsed by 0399 MDT codec;
- MPSS span exactly `0x8bc00000..0x9ee00000`;
- 0404 clean patch application against the 0396 integrated source;
- fixed-profile replay includes 0404;
- standard SMC64 function IDs are used (`0x42000201` init,
  `0x42000206` shutdown), distinct from the legacy ADSP SMC32 helper.

The next step after CI is a new static image/preflight. Only then does this
candidate reach the point where one RAM-only `fastboot boot` may be requested.
