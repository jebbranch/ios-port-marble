# Follow-up 2: content scan and stall-mode results

**2026-12-09 11:15 GMT (London)**

## Content scan — nothing found, and only a few buffers are scannable

At fault I scan the CPU-visible contents of every mapped buffer of the faulting VM for the low
dword `0xc002c000` and for the full 8-byte pair. Coverage line from the log:

```
MARBLE CONTENT SCAN: buffers=11 words=2188288 hits=0 far=0x10c002c000
```

Only **11 of the 60–130 live mappings** have a kernel CPU alias at all (the rest are imported or
system-memory objects with no direct mapping), so the scan covers about 8.7 MiB. No occurrence of
either form, adjacent-word check included.

## Stall mode — engaged, but the CP registers are not describing an IB we can read

I enabled stall on the SMMU context (`SCTLR` stall bit). It takes effect: the fault status now reads
`fsr=0x40000000`, i.e. the SS (stalled) bit with no cause bits left, and the existing `endFault`
path terminates the transaction with `CB_RESUME.TnR` before the GPU restart, so the device stays
usable.

But the CP registers at that moment are not usable evidence yet:

- One boot: `IB1 = 0x102728000, rem = 2189` — but that address is one of our submitted buffers with
  `bytes = 984`, so `rem` cannot belong to it.
- Another boot: `IB1 = 0x107540000, rem = 0` — the CP is parked at the end of an IB again.
- In both, the address reported by `CP_IB1` is **not inside any mapping of the faulting VM**: my
  attempt to read 512 bytes at `CP_IB1_BASE` to name the pass failed (`peekWords` refused), which
  only happens when the address is not in that VM's mapping list.

So either the CP_IB registers are stale/unreliable after a stall on this part, or the CP really was
pointing at an address this VM does not map — which would be a second, independent anomaly.

## Current state

- Address still `0x10c002c000`-shaped (256 MiB-aligned base + `0x2c000`), read (`wnr=0`), not in any
  live or recently released buffer of any process.
- Content scan: no occurrence in the buffers we can see.
- Stall: SS bit set, but no trustworthy IB/position yet.
- Budget: **340 of 350 boots used.**

## Question

1. Is `CB_FAR` the right register to trust here, given `fsr` ends up as `0x40000000` (SS only, no
   cause bits) once the transaction is stalled? Could the cause bits be consumed by the stall
   handshake, making the address we read belong to the *previous* fault?
2. If `CP_IB1_BASE`/`REM_SIZE` are not reliable after a stall, is there a better source for "which
   draw was in flight" on a730 — the SQE's context dump, the ROQ/MEQ, or the preemption record?
3. Given only 11 buffers are CPU-visible, is it worth adding a slow path that reads the non-visible
   buffers through the SMMU/DRAM helper (bounded, a few MiB) to complete the content scan?
4. With ~10 boots left, would you spend them on (a) completing the content scan, (b) attributing the
   fault through a different block-level register, or (c) stopping and shipping the self-healing
   behaviour as the accepted state for now?
