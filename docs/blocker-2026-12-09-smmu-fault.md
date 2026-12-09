# Blocker: periodic GPU SMMU context fault at a 256 MiB-aligned plus fixed-offset address

**Written:** 2026-12-09 10:07 GMT (London)
**Updated:** 2026-12-09 10:45 GMT — corrected the fault-address width (see §0) and added the
measurements that correction made possible.

**Platform:** a phone running a hobby XNU port with a custom Adreno kernel driver.
GPU: Adreno 730, chip ID `0x7030002`. Userspace graphics: a Metal frontend translating through
Vulkan (Mesa turnip plus a custom Darwin backend) into that kernel driver.

**How it is run:** the kernel is booted as a RAM-only image; logs are read back from a ring buffer
the kernel keeps in unused space at the end of a partition. Each experiment needs a full reboot,
which is why the iteration budget matters.

---

## 0. Correction to the first version

The first version said the faulting address was below 4 GiB. That was **an instrumentation bug, not
a hardware fact**: the driver read only the low word of the SMMU's 64-bit FAR register (`0x60`) and
never read `0x64` (FAR[63:32]), and the field was declared 32-bit. With both words read, the
addresses are:

```
0x10c002c000   (71.9 GiB)   most frequent
0x30a002c000   (208  GiB)
0x0a002c000    (2.7  GiB)
```

All are inside the 48-bit client window (`0x100000000` + `0xffff00000000`). The rest of this
document uses the corrected reading.

## 1. Symptom

During normal UI rendering the GPU raises an SMMU **context fault**. A fault-handling change already
merged makes it survivable (`endFault` + GPU restart + retry request instead of poisoning the
address space), so the device stays usable, but every fault is a full GPU reset: the UI freezes
briefly and the shell occasionally resprings. The goal is to remove the fault.

## 2. Address-space context

| Item | Value |
| --- | --- |
| SMMU IDR0 / sCR0 | `0x4c017e18` / `0x2f0406` |
| Client VA start / size | `0x100000000` / `0xffff00000000` |
| GPU streams (SMR slots 1–4) | SIDs `0x000`, `0x001`, `0x400`, `0x401` → context bank 20 |
| GMU stream (slot 0) | SID `0x005` → context bank 21 |
| Fixed kernel GPU addresses | SQE `0x100000`, ring `0x200000`, memptrs `0x300000`, power-up `0x301000`, scratch `0x302000`, preempt records `0x10000000…`, second ring `0x30000000…` |
| GMEM reported to userspace | 2 MiB, `gmem_base = 0` |

The observed process VM at fault time holds 60–130 live buffers spanning `0x100000` to about
`0x107ee8000` (4.3 GiB). The faulting addresses are far above that.

## 3. A representative fault record (corrected)

```
MARBLE SMMU OBSERVE: status=0xb global=0 id0=0x4c017e18 scr0=0x2f0406 ctx=0x1
                     ctxfsr=0x80000402 far=0x10c002c000 fsynr=0x1f0001 multi=1 wnr=0
MARBLE VM MAPS: live=94 low=0x100000 high=0x107ee8000 far=0x10c002c000 inside=0
                below=0x107830000+7045120 above=0
MARBLE FAULT GPU: GPU hardware status=1 irq=0 fault=0/0 protect=0/0 IB=1:0183c000/0
MARBLE FAULT CP:  ib=0x10183c000 rem=0
```

Readings:

- `ctxfsr` bits [5:0] = `0x02`: **translation fault** (walk found no valid entry). Bit 10 is the
  AArch64 format marker, not an error.
- `multi=1` on most faults: several faults arrived before the first was cleared; FAR is the first
  latched one.
- `wnr=0`: the faulting access was a **read**.
- `fsynr=0x1f0001`: the low 16 bits carry SID `0x0001`, one of the GPU's own streams.
- `RBBM_INT_0_STATUS = 0`, `CP_HW_FAULT = 0/0`, `PROTECT = 0/0`: the GPU latched no error of its own.
- The CP was at the end of an indirect buffer (`rem=0`); very often that buffer is a **20-byte
  turnip command buffer** containing one `CP_EVENT_WRITE7` (opcode `0x46`) with event `0x04`
  (`CACHE_FLUSH_TS`), target `0x1_0000415c`, value `2`.

## 4. What the corrected address buys us

Subtracting the constant offset `0x2c000` from each observed address gives a **256 MiB-aligned
base** in every case:

| far | base (256 MiB units) |
| --- | --- |
| `0x10c002c000` | `0x10c0000000` (268 × 256 MiB) |
| `0x30a002c000` | `0x30a0000000` (778 × 256 MiB) |
| `0x0a002c000` | `0x0a0000000` (10 × 256 MiB) |

So the failing access is consistently `base + 0x2c000`, where the base is a large, 256 MiB-aligned
quantity and the offset is fixed. The base is not any buffer address the process VM holds (its
buffers are 4 KiB-granular around 4.0–4.3 GiB).

## 5. What has been measured and ruled out

### 5.1 Not a page-table-switch race

At each fault the driver logs the table the ring last installed and the faulting VM's TTBR0; 14 of
16 faults had them equal (`same=1`). The GPU was running this VM's table.

### 5.2 Not stream routing or SID configuration

Live SMR/S2CR at fault time: SIDs `0/1/0x400/0x401` → CB 20, GMU SID 5 → CB 21, free slots
`s2cr=0x20000`. The sibling-port slot normalisation (rewriting `0x000203ff` to `0x00020000` before
attach) was implemented; faults did not change.

### 5.3 Not the address appearing literally in the command stream

Every submitted buffer is scanned (all buffers of the last three submissions, plus two levels of
followed sub-buffers, with the follow rule generalised to any client-VA `[lo, hi, count]` packet so
that state groups are included) for:

- the literal address,
- any word whose low 20 bits are `0x2c000`,
- any 64-bit pair whose low half is such a word.

Result: **zero** occurrences of `0x10c002c000` or any pair forming it. The hits that do exist are
legitimate `CP_INDIRECT_BUFFER` payloads (`0x1_0272c000`, `0x62c000`, `0x1d2c000`, …) with correct
high halves.

### 5.4 Not a truncation of a live mapping

At fault the address is tested against the VM's live mapping list (`inside=0`), and also in its
low-32 form `0xc002c000`, which lands in the deliberate hole between the kernel buffers (top
`0x30008000`) and the client window (`0x100000000`).

### 5.5 Not a recently mapped or unmapped buffer, in any process

A global 64-entry ring records every map and unmap across all process VMs (`iova`, size, kind, VM
identity). At fault, the raw address, its low 32 bits, and both 256 MiB-aligned bases are checked
against the ring: **no match**.

## 6. What is still unexplained

Something issuing through the GPU's stream performed a **read** at `0x10c002c000` — a 256 MiB-aligned
base plus a fixed `0x2c000` offset — while the GPU was running the correct page table, and the
address matches no live or recently released buffer in any process. The GPU latched no error of its
own.

### Hypotheses still standing

1. **A descriptor or packet field carrying a wrong high half.** The low 20 bits are constant while
   the base varies by tens of GiB, which is what a corrupted or misinterpreted 64-bit descriptor
   field looks like. We cannot see descriptors that live in buffers the command stream does not
   name with a followable `[lo, hi, count]` packet.
2. **A register written with a large value** (e.g. a base register) whose low bits then act as the
   offset; the three bases being 256 MiB-aligned would follow from the register's granularity.
3. **Another engine** (CCU/UCHE/VPC) issuing the read under this stream, which is consistent with
   `RBBM_INT_0_STATUS = 0`.

### Discarded

- page-table switch ordering; SID/SMR configuration; the address in any reachable command stream;
  truncation of a live mapping; recent map/unmap of any process; cache write-back (the access is a
  read, not a write).

## 7. Questions

1. Given a **read** at `0x10c002c000` = (256 MiB-aligned base) + `0x2c000`, what Adreno 7xx structure
   could produce that base? A 64-bit descriptor field whose high half is wrong is our best guess;
   can you name the descriptor/field families most likely to be read by CCU/UCHE during or just
   after a `CACHE_FLUSH_TS` event?
2. The three bases are exact multiples of 256 MiB. Is there an Adreno register or packet whose
   address field is expressed in 256 MiB units, or whose alignment is 256 MiB, that could leak into
   an address?
3. Is it worth putting the SMMU in stall mode to capture the transaction attributes and the block
   that issued it, rather than inferring from registers? What is the cheapest way to attribute a
   fault to a specific GPU block on a730?
4. If the next step must be another boot or two, which measurement would you spend them on: scanning
   all live process VMs (not just the recent ring), logging every state-group buffer the CP reads,
   or forcing sysmem rendering to remove GMEM/binning from the picture?

## 8. Cost

Kernel rebuild 3–4 minutes, image build 1 minute, boot plus log extraction 4 minutes.
Boot budget for this line of work: 350 total, **334 used, 16 left**.

## 9. Evidence available on request

Per fault the transcript contains: SMMU FSR/FAR (both words)/syndrome/WNR/MULTI, the SMR/S2CR table,
GPU status registers, the CP's current indirect buffer and remaining length, the last three
submissions' buffers, the VM's live mapping extent and the nearest mappings on both sides, and the
whole-buffer scan results. Nothing from a private repository is needed; this brief is self-contained.
