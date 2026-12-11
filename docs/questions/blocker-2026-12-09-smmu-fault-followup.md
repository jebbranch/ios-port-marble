# Follow-up: results of the three checks you asked for

**2026-12-09 10:45 GMT (London)**

## 1. FAR width — you were right, it was a bug

The driver read only `0x60` and stored it in a `uint32_t`; `0x64` (FAR[63:32]) was never read.
Fixed and re-booted. True fault addresses:

```
0x10c002c000   (71.9 GiB)  — most faults
0x30a002c000   (208  GiB)
0x0a002c000    (2.7  GiB)
```

All inside the 48-bit client window. Everything I said earlier about "below 4 GiB" was that
truncation.

## 2. FSR / FSYNR

- `ctxfsr = 0x80000402` on most faults: MULTI set, FS = translation fault. `multi=1` is now logged
  explicitly; the fault is a burst and FAR is the first one latched.
- `wnr=0` on every fault we have re-read since: the failing access is a **read**. That kills the
  cache-write-back reading of hypothesis B.
- `fsynr=0x1f0001`: low 16 bits = SID 1 (a GPU stream).

## 3. Unmap/deferred-free check — implemented, nothing matches

A global 64-entry ring now records every map and unmap across **all** process VMs (iova, size, kind,
identity). At fault, four forms of the address are tested against it — raw, low 32 bits, raw with low
28 bits cleared (the 256 MiB base), and low-32 with low 28 cleared. **Zero matches.**

For reference, the faulting VM's live buffers span `0x100000` to `0x107ee8000` and the fault address
is tens of GiB above every one of them (`inside=0`, `above=none`).

## 4. New structural fact

Subtracting the constant offset `0x2c000` from each address gives a **256 MiB-aligned base** every
time:

| far | base |
| --- | --- |
| `0x10c002c000` | `0x10c0000000` = 268 × 256 MiB |
| `0x30a002c000` | `0x30a0000000` = 778 × 256 MiB |
| `0x0a002c000` | `0x0a0000000` = 10 × 256 MiB |

Same constant offset, same alignment, three different bases tens of GiB apart. Our client buffers are
4 KiB-granular around 4.0–4.3 GiB, so these bases are not buffer addresses.

Other readings stay as before: `RBBM_INT_0_STATUS = 0`, `CP_HW_FAULT = 0/0`, CP parked at `rem=0`
at the end of an IB that is usually the 20-byte `CP_EVENT_WRITE7` / `CACHE_FLUSH_TS` buffer
(target `0x1_0000415c`, a correct 64-bit address).

Command-stream scans (all buffers of the last three submissions, two levels of followed sub-buffers,
follow rule generalised to any client-VA `[lo, hi, count]` packet so state groups are included) still
find no literal address and no pair that would form it.

## 5. What I would like to know

1. What Adreno 7xx structure produces a **read** at "256 MiB-aligned base + fixed `0x2c000`"?
   A 64-bit descriptor field with a wrong high half is my only candidate, but I cannot name which
   descriptor family is read by CCU/UCHE right after a `CACHE_FLUSH_TS`.
2. Is the 256 MiB granularity a clue — is there a register or packet whose address is expressed in
   256 MiB units, or whose natural alignment is 256 MiB, that could leak into an address?
3. With `RBBM_INT_0_STATUS = 0` and a read fault, which block is the most likely issuer, and is stall
   mode (freeze the transaction, then read block state) cheaper than more guessing?
4. If you had 16 boots, which single measurement next: scan every live process VM (not just the
   recent ring), log every state-group buffer the CP reads, or force sysmem rendering to take
   GMEM/binning out of the picture?
