# 0405 — single RAM-only PAS4 MPSS lifecycle diagnostic

This phase is prepared offline and must stop before device access. It is the
first candidate that asks TrustZone to prepare the MPSS carveout, copies all
MDT load segments, and authenticates/releases the modem.

## Frozen boot selectors

- PAS ID: `marblemodempas=4`
- ADSP: `marbleadsp=0` to exclude a concurrent Q6/SCM lifecycle
- Automatic Recovery return: `marblereboot=1`
- MPSS base and size: `0x8bc00000` and `0x13200000`
- MDT source: the local read-only extracted modem pieces packed into the
  private MARBLEFW1 RAMDisk
- Metadata source: 6,364-byte MDT header/program-header/hash sequence copied
  to `0xf5000000`
- Expected MDT geometry: 30 valid PT_LOAD entries, min `0x8bc00000`, aligned
  span `0x13200000`
- Two MDT BSS tails start at byte offset 3 modulo 4. The physical zero helper
  must write an aligned byte prefix before 32-bit Device-memory stores.

## Required CI and static gates

- XNU full Build and patch/marker gate pass for the exact candidate commit.
- Fixed-profile replay and profile host gate pass.
- `tools/test_marble_modem_lifecycle.py` passes with strict Clang,
  ASan/UBSan, and mocked SCM/physical-memory callbacks. It covers success,
  invalid PAS id, INIT refusal, MEM_SETUP failure, segment-copy failure, AUTH
  failure and shutdown cleanup. It tests the exact production
  `sa_zero_phys()` helper against unaligned BSS start/end.
- Static verifier confirms one CNTP patch, exact kernel/payload/RAMDisk/image
  bytes, PAS4 selector, `marbleadsp=0`, and exactly one lifecycle marker in the
  kernel and Android boot image.
- Static verifier re-parses the packaged MDT and confirms every nonempty
  PT_LOAD `.bNN` piece is present and at least its declared file size.

## Ring verdict

Success requires a ring matching the frozen `marbletime`, with one each of the
following markers in order:

1. PASQ0404 begin for PAS 4
2. INIT return `0 r1=0`
3. MEM_SETUP return `0 r1=0`
4. Exactly 30 load-segment lines matching valid MDT PT_LOAD entries
5. AUTH_AND_RESET return `0 r1=0`
6. `LIFECYCLE0405: auth accepted, MPSS remains running`
7. Automatic reset and return to Recovery

If any failure occurs after successful INIT, require a successful
`FAILSHUT0405` marker before reset. A missing marker, nonzero result, fewer or
more segment lines, XPU/abort/SMMU fault, panic, or missing Recovery return
fails the run. Do not repeat without analyzing that ring.

## Risk and scope

Ownership for the `0xf5000000` metadata page remains unproven across an
ABL-to-XNU boot. The PAS4 INIT/SHUTDOWN rounds showed TZ accepted the bytes in
those transactions. MEM_SETUP is a new operation that configures a 306 MiB
reserved carveout. AUTH_AND_RESET can leave MPSS running. The next single run
is explicitly a known-risk diagnostic within the user's standing authorization.

No modemst/persist access, NV request, RMTFS transaction, flash or partition
write is intended. A successful lifecycle does not prove signal. It would prove
only that MPSS was authenticated and released. Signal still depends on the
remoteproc-ready, SMEM/SMP2P, GLINK/QRTR/QMI and userspace service path.

Modem budget before this candidate is 4/500. The candidate uses one boot.
