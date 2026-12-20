# Sensor and baseband port · 0395 zero-boot gate

Date: 2026-12-20. Target: marble / XNU 8796 / iOS 16.7.16, serial
`2aa26095`. This is an offline engineering gate, not a boot candidate.

## Frozen scope and safety

- No device access, firmware extraction, image build, or boot was performed.
- No GPU, `persist`, `modemst`, partition, or bootloader write path is in scope.
- Sensor and modem bring-up remain independent tracks; enabling both in one
  candidate is not part of this plan.
- The iOS 27 / 24B119 reference is a source of protocol and board clues only.
  Its 16 KiB kernel, sensor-only launcher, and cellular package are not directly
  compatible with this XNU 8796 / iOS 16 target.

## Sensor track

The current patch series has a Marble touchscreen `IOHIDEventService`, but no
SLPI, SSC, motion-sensor, or sensor-user-client implementation. That touchscreen
provider is useful as an event-publication reference; it does not establish the
CoreMotion contract.

The saved live FDT separately declares `slpi_region@88000000` at
`0x88000000..0x89900000` (25 MiB, `no-map`) and points
`remoteproc-slpi@02400000` at that region. This is distinct from MPSS and is a
plausible firmware load domain, not proof that the current XNU boot ADT exposes
it or that the required SLPI firmware is available locally. The current local
firmware directory contains ADSP files only; no `slpi2.mdt` / `slpi2.b*` input
was found.

The smallest sensible port is staged:

1. Keep the SSC/QMI wire codec independent of MMIO and firmware lifecycle, and
   validate it with bounded host tests.
2. Separately establish the SM7475 SLPI resource contract: PAS ID, reserved
   memory, RPMh votes, SMP2P/IPCC signals, GLINK `IPCRTR`, and QRTR endpoint.
   Do not reuse the ADSP endpoint or its owner state as if it were SLPI.
3. Add an `IOHIDEventService` sensor publisher only after identity, units,
   timestamps, and sample bounds are frozen. Count CoreMotion as supported only
   after an iOS 16 consumer receives live samples; kernel HID submission alone
   is insufficient.

The external reference branch must be re-pinned before importing source because
its remote head changed during inspection. No reference code has been copied
into this patch series.

## Baseband track

The live marble FDT identifies:

- `slpi_region@88000000`, `no-map`, size `0x01900000` (25 MiB), separately
  referenced by `remoteproc-slpi@02400000`;
- `mpss_region@8bc00000`, `no-map`, size `0x13200000` (306 MiB), used as the
  first `remoteproc-mss` memory region;
- a second, reusable 32 MiB CMA region whose alloc-range is below 4 GiB, used
  as the MSS metadata/DMA pool by the vendor layout.

The current boot ADT exposes only general DRAM at `0x840000000` for 4 GiB and
has an empty `chosen/memory-map`. Thus ordinary XNU kernel allocation is not
evidence of a below-4-GiB PAS metadata address. The reusable CMA declaration is
not an XNU allocation guarantee. The MPSS carveout itself must never be treated
as a metadata pool.

The offline check is implemented in
[`tools/check_modem_memory_gate.py`](../../tools/check_modem_memory_gate.py)
and its hermetic tests in
[`tools/test_modem_memory_gate.py`](../../tools/test_modem_memory_gate.py).
Current evidence is summarized in [`static-audit.json`](static-audit.json).

Before any modem experiment, the next design gate is to identify a disjoint,
explicit low-PA metadata source that XNU can safely own throughout PAS init.
Only after that is proven should a separate read-only PAS capability probe be
considered. Do not call `PAS_MEM_SETUP`, stream firmware, authenticate, reset,
or enable the modem under this plan.

## Validation performed

- `python3 -I tools/test_modem_memory_gate.py` — 4 synthetic tests passed:
  accepted layout, reversed MSS memory-region rejection, wrong SLPI
  memory-region rejection, and missing `no-map` rejection.
- `python3 -I tools/check_modem_memory_gate.py --live-dts
  /Users/huxiaoshi/Desktop/marble-ios/logs/fdt/marble-live.dts --boot-adt
  out/marble.adt` — parsed the saved live FDT and exact current boot ADT.
- `python3 -m py_compile tools/check_modem_memory_gate.py
  tools/test_modem_memory_gate.py` and `git diff --check` passed.

No conclusion about runtime PAS support or sensor runtime behavior is made by
these offline checks.
