# Result — 0399 MDT and 0400 SMEM/SMP2P

Date: 2026-12-21 (+08:00)

## Passed

`0399-marble-modem-mdt-codec.patch` now replays from the committed 0398
post-image baseline and includes:

- ELF32/ELF64 little-endian header and program-header validation;
- Qualcomm hash-segment and relocatable-image checks;
- metadata extraction from packed and in-file hash layouts;
- checked relocatable/fixed placement and page-rounded span;
- split `.bNN` mapping with independent per-piece callbacks;
- zero-filled gaps and full joined-byte verification.

The strict host gate ran both ELF widths under AddressSanitizer and Undefined
BehaviorSanitizer. It passed all 577 truncation lengths and 8,192 deterministic
header mutations in addition to the positive, negative, callback-error and
placement cases.

`0400-marble-modem-smem-smp2p-codec.patch` replays from the 0399 committed
baseline and includes:

- SMEM TOC/partition validation, 32-bit aligned bounded access, uncached item
  walking, allocation and lookup;
- checks for partition size, canary, padding, free-list bounds, arithmetic
  overflow and corruption;
- SMP2P name length, counts, PID/version, entry-index and null-pointer checks;
- outbound bit updates, feature negotiation, restart-done/restart-ack handling
  and inbound change reporting.

The SMEM/SMP2P host gate passed with ASan/UBSan. The tests use only synthetic
caller-owned arrays; no MMIO, IPCC, remote processor, firmware or device is
involved.

`0401-marble-modem-glink-qrtr-codec.patch` replays from the 0400 committed
baseline and includes:

- GLINK version/open, intent advertisement, data and bounded FIFO polling;
- QRTR hello, service announcements, remote service list, data routing and
  resume flow-control;
- QMI framing/TLV parsing and service-locator response construction;
- null, callback, FIFO/packet length, name-length and arithmetic-overflow
  fail-closed checks.

The GLINK/QRTR host gate passed with ASan/UBSan, including two synthetic
endpoints exchanging data over caller-owned FIFOs and 49 QRTR/QMI/service
locator checks.

`0403-marble-modem-rmtfs-codec.patch` adds a pure RMTFS/QMI codec. It handles
OPEN, CLOSE, RW_IOVEC, ALLOC_BUFF, GET_DEV_ERROR and FORCE_SYNC using only a
caller-owned part catalog and window. It validates client IDs, path lengths,
direction, vector count, sector arithmetic, physical-to-window offsets and
both source/destination bounds. It does not read files, map physical memory,
assign PAS ownership, touch modemst/persist, ring IPCC or wait.

The strict host gate passed under ASan/UBSan for open/catalog lookup, buffer
advertisement, both bounded copy directions, invalid/out-of-bounds vectors,
unsupported messages and short output capacity. The linked witness is:

```text
MARBLE RMTFS0403: qmi=1 bounded=1 hardware=0
```

Additional gates passed:

- strict Clang syntax checks with `-Wall -Wextra -Wformat=2 -Werror`;
- 0399/0401 clean replay and byte-for-byte source comparison;
- fixed-profile host test and 0398 forward replay;
- 0403 clean replay, strict Clang syntax and RMTFS host gate;
- CI workflow marker/test wiring syntax checks.

Linked witnesses:

```text
MARBLE MDT0399: codec=2 hardware=0
MARBLE QCOMIPC0400: smem=1 smp2p=1 hardware=0
MARBLE GLINK0401: codec=1 hardware=0
MARBLE QRTR0401: qmi=1 servloc=1 hardware=0
MARBLE RMTFS0403: qmi=1 bounded=1 hardware=0
```

## Not passed / not attempted

This is not a baseband bring-up result. There is still:

- no validated `modem.mbn`/MDT input set in the project work scope;
- no PAS init, mem-setup, auth, reset or MPSS/SLPI firmware start;
- no SMEM physical mapping, IPCC doorbell, GLINK/QRTR/QMI runtime, RMTFS, IPA/GSI,
  DMS/NAS/UIM/WDS or CommCenter runtime;
- no proof of a disjoint XNU-owned below-4-GiB metadata/RMTFS pool;
- 0403 has no device boot; it remains an offline codec slice.

CI follow-up: #528 compiled the kernel but its profile host gate initially
failed because `tools/test_marble_profile.py` did not include the new
`QcomRmtfs.h/.c` in its generated stub compile. Commit `9171bc4` added that
test wiring; CI #529 then passed Build, patch/marker gate, Collect and
`kernel-profile` publication. Its `BUILD-IDENTITY.txt` matches `9171bc4` and
the published kernel asset digest is
`sha256:1ec5a3d448f4f7169b7eb8c21e207ccda239c4544a2104d5fb22e35a0f356434`.

The independent 0396 PAS query remains the controlling hardware result:
PAS 4 and PAS 12 returned `x0=0, x1=0` (unsupported) on the matched unit.
These codec passes do not override that result or authorize a PAS policy
bypass.
