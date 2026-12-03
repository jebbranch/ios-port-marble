# Wi-Fi 32-bit MSI + RAMDisk firmware / boot79 — result

Date: 2026-12-03 (Asia/Taipei). Frozen criteria: [`criteria.md`](criteria.md),
commit `f1c7c63`. Criteria were not edited after boot.

## Decision

**MSI capability + 128 MiB DMA allocation + SMMU stream/bank planning PASSED;
SMMU commit halted at `CONTEXT_CHECK` (`CB74` non-zero `SCTLR` readback, `EBUSY` / `errno=16`).**

Captured device trace in [`../../logs/ring-wifi-msi-boot79-20261203.txt`](../../logs/ring-wifi-msi-boot79-20261203.txt):

```text
366: SWEET MARK: wifi pcie v2 stage=3 id=0x110317cb subsystem=0x10817cb bar=0x60400004 bytes=0x200000 soc=0x400c1211 sub=0x1016d0e1
367: SWEET WIFI RUNTIME: map-pcie a=0x60400000 b=0x200000
368: SWEET WIFI RUNTIME: msi-cap a=0x50 b=0x5
369: SWEET WIFI RUNTIME: map-smmu a=0x15000000 b=0x4000
370: SWEET WIFI RUNTIME: smmu-banks a=0x4b b=0x1
371: SWEET WIFI RUNTIME: wired-alloc a=0x8000000 b=0x4000
379: SWEET WIFI RUNTIME: map-dma-wc a=0x8 b=0x49400000
383: SWEET WIFI RUNTIME: smmu a=0x1 b=0x4a0080
384: SWEET WIFI RUNTIME: smmu a=0x2 b=0x4a0006
385: SWEET WIFI RUNTIME: smmu-rejected a=0x10 b=0x2
390: SWEET WIFI: runtime exit errno=16 milestone=5
```

Significance:
1. **32-bit MSI capability accepted**: `msi-cap a=0x50 b=0x5` (offset `0x50`,
   `MMC=5` = 32 vectors, 32-bit addressing). No `cfg-write-mismatch` occurred in `capabilities()`.
2. **SMMU GR0/GR1 & 128 MiB DMA arena succeeded**: `map-smmu a=0x15000000 b=0x4000`,
   `smmu-banks a=0x4b b=0x1` (`cb_count=75`, `candidate_count=1` for `CB74`),
   `wired-alloc a=0x8000000 b=0x4000`, `map-dma-wc a=0x8 b=0x49400000` (`backing_pa=0x849400000`,
   8192 contiguous 16 KiB pages verified and write-combine mapped).
3. **SMMU route planning succeeded; context-bank check rejected on `status != 0`**:
   - `smmu a=0x1 b=0x4a0080`: `SW_WIFI_SMMU_SNAPSHOT` (`bank=74`, `slot=128`).
   - `smmu a=0x2 b=0x4a0006`: `SW_WIFI_SMMU_CONTEXT_CHECK` (`bank=74`, `slot=6`).
     Passing `sweet_wifi_dma_plan_route()` confirms SID `0x1c01` is unmapped in GR0,
     no valid S2CR points to `CB74`, and stream slot `6` is a free `S2CR=0x20000` fault slot.
   - `smmu-rejected a=0x10 b=0x2`: `sweet_wifi_smmu.c` line 117 requires `status == 0`
     (`CB74` `SCTLR == 0` identically) instead of checking `!(status & 1u)` (`SCTLR.M == 0`),
     and does not log the read `SCTLR` value on `EBUSY`. Notice `docs/status-log.md` line 1167
     already showed idle Marble SMMU context banks reading `sctlr=0xe0` (`M=0` with reset bits set)
     rather than `0`. Further diagnosis/fix must inspect the actual `CB74` (`SCTLR`, `CBAR`, `CBA2R`)
     value without assuming `M=0` before hardware readback.

Budget after this attempt is **79/120**.

## Execution, preflight, and identity

- ADB preflight (`2aa26095`, `marble` / `PKG110` / `SM7475`):
  - `userdata` (`/dev/block/sda33`) geometry: `start=24858624`, `size=470183896` sectors.
  - HFSX read-only header at `skip=53529600` (`+1024` byte offset):
    `signature=HX`, `version=5`, `file_count=196596`, `folder_count=148228`,
    `allocation_block_size=4096`, `total_blocks=4194304`, `free_blocks=743294`;
    4KiB block SHA-256 `a78e5945c5148f1864759aaea31df8e72b0fcc156c3f4b1b704b36ec258b450c`,
    512B header SHA-256 `744185e341283ad656fc132591a3b702ea1810b0da87c2e885bd8929fe4c923f`.
  - Pre-ring: `logs/raw/ring-wifi-msi-boot79-pre-20261203.bin`
    (`0746a4ae9d12750599f5a7624b1a29b2bd1af5ca45594ede1aec9f1e4e907b32`) and
    `logs/ring-wifi-msi-boot79-pre-20261203.txt` (`total=104660`, `seq=58`).
- Fastboot identity & boot:
  - `2aa26095`, `product: marble`, `max-download-size: 805306368`.
  - Log: [`../../logs/boot-wifi-msi-boot79-20261203.log`](../../logs/boot-wifi-msi-boot79-20261203.log)
    (`Sending 'boot.img' (63596 KB) OKAY [1.497s]`, `Booting OKAY [0.107s]`, total `1.632s`).
- Post-boot raw ring: [`../../logs/raw/ring-wifi-msi-boot79-20261203.bin`](../../logs/raw/ring-wifi-msi-boot79-20261203.bin),
  4,198,400 bytes, SHA-256 `8150b0c10e424f2a7b4d32f6e2fee0064049b9116fafb47c233c636c61f60d34`.
  SWEETLOG v1, capacity 4,194,304, `total=115569`, `seq=0` (advanced bytes and fresh identity).
- Decoded ring: [`../../logs/ring-wifi-msi-boot79-20261203.txt`](../../logs/ring-wifi-msi-boot79-20261203.txt),
  115,569 bytes, SHA-256 `7fd150109eafbc89d9f56e2ea76be861f137455e5d6a6496e0281dc9c31656ce`.
  Line 389 matches `sweettime=1796271084` and `unentitled_ios_sim_launch=1`.

## Frozen gate assessment

| Gate | Evidence and verdict |
| --- | --- |
| Identity | Passed (`sweettime=1796271084`, `total=115569`, valid SWEETLOG v1). |
| Isolation | Passed: `embedded=1 admitted=1` (181), touch disabled (159–160), audio/ADSP disabled (183–184), GPU=0, no GPU/GMU activity. |
| Endpoint | Passed: line 366 `id=0x110317cb subsystem=0x10817cb bar=0x60400004 bytes=0x200000 soc=0x400c1211 sub=0x1016d0e1`; masked `map-pcie a=0x60400000 b=0x200000` (367). |
| MSI capability | Passed: line 368 `msi-cap a=0x50 b=0x5`; no `reject=msi-32bit` or `cfg-write-mismatch`. |
| SMMU / DMA | Partial pass / Failed at `CONTEXT_CHECK`: `128 MiB` contiguous DMA arena (`0x849400000`) + GR0/GR1 validation + stream slot `6` planning passed; `CB74` `SCTLR != 0` triggered `smmu-rejected a=0x10 b=0x2` (`errno=16`) before context write, `bme-enable`, `SWEETFW1` firmware read, or transfer. |
| Completion / stability | Device reset cleanly back to Android; no kernel panic in window; `launchd`, `SpringBoard` (1846, 1901) ran normally. |
