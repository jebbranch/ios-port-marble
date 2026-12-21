# UniXNU_marble cellular reference review

Date: 2026-12-21. Scope: read-only feasibility review of the user-provided
`ad1095445/UniXNU_marble` branch
`codex/ios27-sensor-cellular-20261220`, observed HEAD
`959bc881bccea6ffb83698569e70a55f459f70d6`. No source was copied or changed;
no image was built and no device was accessed.

## Finding

The reference contains a real MPSS bring-up path, not only a CoreTelephony
facade. Its `package/MarbleModem.cpp` implements MDT input, PAS ID 4 startup,
RPMh, SMEM/SMP2P, GLINK `IPCRTR`, QRTR/RMTFS and a QcomBaseband/Xigua system
bridge. The pinned local source note names QcomBaseband `dd0199cf...` and
Xigua `cba129f...`.

The reference's recorded `native16k-13a` run reached modem stage 12, had both
SIM slots ready and WDS ready. Later `native16k-13l` records 5G, IMS, DNS and
HTTP on the tested slot. That demonstrates a working MPSS plus cellular-data
path on the reference system; it does not establish every voice/call path as
complete (the same history records delayed call terminal handling/ABP-reset
work).

## Why it is not a direct fix for this XNU target

1. **Different kernel/runtime baseline.** The reference's own `CURRENT.json`
   names iOS 27.2 build 24B119 and 16 KiB pages. This project is XNU 8796.141.3
   with iOS 16.7.16 / 20H392. The board is also called marble in the reference,
   but its successful run is not evidence that this exact XNU, boot contract
   and physical unit can use the same implementation.

2. **PAS result differs on this unit.** The reference has a read-only stage 731
   path querying PAS IDs 1/4/9, then uses standard PAS init/mem-setup/auth for
   ID 4. Our 0396 identity-matched query got
   `INFO_IS_CALL_AVAILABLE x0=0 x1=1`, then PAS 4 and 12 each returned
   `x0=0, x1=0`. The PAS-4 ID/query convention is already the same standard
   SMC64 form. Do not repeat it or turn `supported=0` into an init/auth attempt.
   The result may be unit/TZ-state specific; the reference run cannot override
   the current unit's evidence.

3. **Its low-PA scratch conflicts with our ownership gate.** The reference
   labels `0x9ee00000` an unused CVP scratch region for PAS metadata; it also
   uses `0x9ee04000` for SCM assignment arguments and `0x9ee10000` for a
   2.5 MiB RMTFS buffer. Our saved live FDT declares
   `cvp_region@9ee00000` as a 7 MiB `no-map` region, immediately after the
   306 MiB MPSS range; camera follows at `0x9f500000`. The local memory audit
   treats CVP/camera as owned carveouts and explicitly forbids borrowing them.
   Therefore those exact reference addresses are not admissible here.
   The separate 32 MiB below-4-GiB CMA declaration is reusable but is not proof
   XNU owns it. A new explicit low-PA handoff/ownership design is required.

4. **Required inputs and coupling are different.** The reference opens
   `/private/var/marble/modem/modem.mbn` and preloads RMTFS files
   (`modemst1.bin`, `modemst2.bin`, `fsg.bin`, `fsc.bin`) into an in-memory
   service. This project currently has ADSP inputs, not a validated MPSS image
   set. The reference MPSS worker also waits for ADSP readiness and reuses its
   IPCC delivery, so it is not an independent file-only driver drop.

## Assessment and safe next step

**Promising reference, but no safe direct cherry-pick and no current proof that
the present target can boot MPSS.** The protocol/driver stack is a useful
porting source after the lower gates are resolved. Work should remain offline:
make a port-gap matrix for 4 KiB/XNU 8796 APIs and every SM7475 resource, reject
all reserved-region aliases, and identify a disjoint below-4-GiB metadata pool
that can be explicitly handed to XNU. Separately reconcile the target's PAS-4
unsupported result through normal vendor-supported configuration only. If the
target still reports unsupported, stop; do not bypass TZ policy or call PAS
init/auth.

The first safe implementation slice is now in the main patch chain as
`0399-marble-modem-mdt-codec.patch`: a pure XNU-side MDT/MBN parser with
metadata extraction, relocatable span/placement and split `.bNN` reading. It
does not call PAS or map hardware. Strict host tests cover synthetic ELF32/ELF64
images, metadata bytes, split reconstruction and bounds; this is a foundation
for the later MPSS worker, not modem enablement.

The resulting source files are `bsd/dev/marble_mdt.c` and
`bsd/dev/marble_mdt.h`; the replay output is in
[`patch-replay-0399.txt`](patch-replay-0399.txt) and the host output in
[`mdt-codec-test.txt`](mdt-codec-test.txt). The patch replay also verifies that
0399 applies cleanly after the existing 0396/0398 chain.

Evidence:

- [0396 PAS result](../sensor-modem-0396/result.md) and
  [0395 memory ownership plan](plan.md) / [static audit](static-audit.json).
- Saved live FDT:
  `/Users/huxiaoshi/Desktop/marble-ios/logs/fdt/marble-live.dts`,
  `mpss_region@8bc00000`, `cvp_region@9ee00000`, `camera_region@9f500000`.
- Reference source: `package/MarbleModem.cpp`, `package/xigua/README.md`,
  and `CURRENT.json` at the observed branch HEAD above.
