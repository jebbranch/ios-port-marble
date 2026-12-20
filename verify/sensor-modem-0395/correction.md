# 0395 evidence-scope correction

Date: 2026-12-21 (Asia/Taipei). Host-only; no device access or boot.
The original plan/report is retained as historical evidence, not silently
rewritten. This correction supersedes the following claims in it.

- `/chosen/dram-base,size` describe reported DRAM, not by themselves the
  allocator's memory contract. In the actual 0394 source,
  `osfmk/arm/arm_init.c:631` distinguishes `gDram*` from `gPhys*`;
  `osfmk/arm64/arm_vm_init.c:1886,1901` derives `gPhysBase/Size` from
  `boot_args.physBase/memSize`.
- `scripts/mkpayload.py` copies the input chosen range into payload header
  fields at `0x38/0x40`. `shim/loader.c:176` copies those fields into boot
  args. The preserved **0394 final payload**, inspected offline, contains
  `phys_base=0x840000000`, `mem_size=0x100000000`. This establishes the
  packaged contract, not live allocator behavior or low-PA ownership.
- XNU `DTMemoryMapRange` objects are **properties** of `chosen/memory-map`,
  not children. The input ADT has no range properties (its `AAPL,phandle`
  is metadata); the final payload ADT contains a `RAMDisk` property at
  `0x8427f8000`, size `0x57c0000`. The old statement that the final boot
  tree has an empty map was incorrect.
- The saved live FDT and old Android iomem snapshot include ordinary RAM
  below 4 GiB, including `0xf4600000+0xba00000`. This is a candidate for
  future ownership analysis, **not permission to write** after ABL handoff.
  Do not borrow CVP/camera/MPSS/SLPI/SMEM, or extend a contiguous VM bank
  across reserved holes.
- An independent `INFO_IS_CALL_AVAILABLE` / `PAS_IS_SUPPORTED` query
  carries a scalar PAS ID, not metadata. Its design does not depend on
  solving the metadata ownership gate. Firmware init/memory setup remain
  blocked. No SCM call was made in this offline audit.

`static-audit-v2.json` records both the input ADT and the final payload,
including SHA-256 identities. The checker now distinguishes their scopes,
counts range properties, rejects malformed payload bounds, never issues boot
approval, and has **10 passing host tests** (4 original + 6 new).

Reproduce:

```sh
python3 -I tools/test_modem_memory_gate.py
python3 -I tools/check_modem_memory_gate.py \
  --live-dts /Users/huxiaoshi/Desktop/marble-ios/logs/fdt/marble-live.dts \
  --boot-adt /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0394-20261220/marble.adt \
  --payload /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0394-20261220/marble-adsp.payload
```
