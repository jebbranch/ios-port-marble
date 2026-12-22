# 0404 PAS-init-only static candidate

This is a preflight record for CI run #534. It is an offline artifact check.
No device was rebooted, no `fastboot` command was run, and no modem or persist
partition was written.

## Passed gates

- CI #534 completed successfully for commit `bf660f223f6e4da5365848230108c55687a92795`.
- The raw kernel has one `MSR CNTP_CTL_EL0` instruction at `0x490388`.
  The packaged kernel differs at that four-byte site only, with a NOP.
- The payload has ten non-empty kernel segments plus one RAMDisk segment.
  Segment bytes match the patched kernel and the RAMDisk bytes match the
  locally packed `MARBLEFW1` blob.
- The Android wrapper is boot image v4. It contains the exact shim Image and
  the shim Image ends with the exact payload.
- The boot line is 283 bytes, contains `marblemodempas=1`, and has a unique
  0404 begin/init/shutdown marker set in the kernel and image.
- The firmware table has 57 entries, including `modem.mdt` (6,364 bytes) and
  its hash piece `modem.b31`. The MDT metadata size is 6,364 bytes.
- The RAMDisk contains the extracted ADSP pieces and modem pieces only. Private
  firmware bytes remain outside the repository and are not uploaded as an
  artifact.

## Deliberately unresolved gate

The probe still targets `0xf5000000`. That address came from a live Android CMA
observation. It is outside XNU's high-DRAM aperture, but there is no proof that
ABL, the shim, and TrustZone transfer exclusive ownership of that range on the
next boot. The static preflight therefore records `ownership_proven=false`.

The next action is one controlled RAM-only device test after an ownership
handoff is established. Until then this image must not be booted.
