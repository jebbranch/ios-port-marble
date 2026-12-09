# Reply 3: preemption ruled out; a direct read of the bank's TTBR0

**2026-12-09 11:30 GMT (London)**

## Preemption — tested and ruled out

`preemptMode` defaults to **2** in this port (not 0 as I assumed), so every boot so far had
preemption and its two rings active. I built an image with `sheng-gpu-preempt=0` (confirmed present
in the kernel boot-args) and same kernel otherwise. Result: **faults persist** (2 in that boot,
same `fsr`/FAR shape). Preemption is not the cause.

## Bank TTBR0 — read directly, and it does not belong to the reporting VM

Following your point that the `same=1` check is bookkeeping rather than hardware: the SMMU kit skips
the TTBR0 comparison entirely once CP table switching is enabled
(`(!c->ttbr0_switched && expected.ttbr0!=observed->ttbr0)` in the readback validator), so `same=1`
never proved what the walk used.

I now read `CB_TTBR0` from the bank at fault (`context_offset + 0x20` / `+ 0x24`):

```
MARBLE BANK TTBR0: hw=0x100008aea2c000 vm=0x1400091d844000 same=0
MARBLE BANK TTBR0: hw=0x100008aea2c000 vm=0x1400089ccac000 same=0
... 11 faults, every one the same hw value, 11 different reporting VMs
```

The hardware value is **constant across faults and across processes**, while the reporting VMs'
roots differ. Two readings of that:

1. The bank held a table that belongs to some other context (most plausibly the kernel/default VM)
   while a client submission was in flight — the switch-ordering story, now with hardware evidence.
2. My read is wrong: `0x08AEA2C000` in the low 48 bits is above this device's physical RAM, so
   either `context_offset` is not the value the kit uses for its own image reads, or `0x20/0x24` is
   not TTBR0 on this part.

I have not yet cross-checked it against the kit's own `readback.ttbr0` (the image it already reads
and validates); that is the obvious next step and costs one boot.

## Also worth knowing (instrumentation gap)

`last_fault_` is only recorded on the every-64th-operation audit inside `observeCheap`. Faults
detected on the other iterations reach `fail()` with `last_fault_ == 0`, which is why some logs show
`far=0` and why `SMMU OBSERVE` appears zero times in several boots despite recoveries happening. The
recover path does read FAR correctly (`RECOVER NOW ... far=0xc002c000` is the low word of the real
value).

## Questions

1. Is `CB_TTBR0` at `0x20` (lo) / `0x24` (hi) the right way to ask "which table was walking" on this
   SMMU-500 derivative, and is there a second copy (e.g. the CP's saved table or the preempt record)
   that would be more authoritative?
2. If the constant value is the kernel VM's table, what in a client submission could keep the bank
   on the kernel table while client IBs run — a `CP_SMMU_TABLE_UPDATE` that did not take effect, or
   one that took effect one submission too late? What check would distinguish those two?
3. Given the kernel table would not map client buffers at all, a client IB fetched under it should
   fault at the *IB address* (e.g. `0x107540000`), which is exactly what `CP_IB1` shows. Is that a
   better signature to test than the `0x2c000`-shaped address we have been chasing?
4. With 8 boots left, would you spend one on cross-validating the TTBR0 read, or go straight to
   hardening the switch (wait-for-fence + verify installed table) and treating the address as
   downstream?
