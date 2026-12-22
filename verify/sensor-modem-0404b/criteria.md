# 0404 PAS-init-only round 2 — probe call site

Round 1 (CI #534, image `out/pas-init-0404-ci534/shim-build/shim-xnu.img`,
boot label `modem-pas-0404-ci534`, `marbletime=1797964800`) booted the kernel
all the way to `PSCI SYSTEM_RESET` and produced **zero** `MARBLE MODEM PASQ0404`
markers. The ring explains why: `MARBLE FIXED1: profile=m1-fixed` is present
(so `marble_log_config()` was entered), `MARBLE CFG1:` is absent (so it returned
at the `marblecfg` guard), and the probe call sat *after* that return.

## Single semantic variable

`marble_modem_pas_probe()` moved from the tail of `marble_log_config()` to
`marble_log_start()`, immediately after `marble_log_config();`. Nothing else
changes: PAS id 4, metadata PA `0xf5000000`, INIT → SHUTDOWN sequence, firmware
blob, and boot line stay identical.

## Why the new site is known to execute

`marble_log_start()` reaches `kernel_thread_start(marble_log_thread, ...)`, and
every ring file this project has pulled was written by that thread. A call
placed before it therefore runs on any boot that produces a ring at all.

## Verdict criteria (falsifiable, fixed before the boot)

1. **CALLED**: exactly one `MARBLE MODEM PASQ0404: begin pas=4 meta=0xf5000000`.
   Zero occurrences ⇒ the call site is still gated; stop, do not re-boot.
2. **INPUTS**: an `MARBLE MODEM PASQ0404: init ret=… r1=… r2=…` line. If instead
   one of `no RAMDisk blob`, `bad blob`, `bad modem.mdt`, `metadata invalid`,
   `hash piece missing`, `metadata copy failed` appears, the probe ran but its
   inputs are wrong — record which one verbatim.
3. **INIT**: `ret=0 r1=0` means TrustZone accepted the MPSS metadata. In that
   case a `shutdown ret=…` line must follow, because the probe always shuts the
   subsystem back down after a successful init.
4. **SAFETY**: no `XPU`, `abort`, `SMMU fault`; no `shutdown` line without a
   preceding `init` line; the ring must end in `PSCI SYSTEM_RESET` and the
   device must return to `recovery`.
5. **IDENTITY**: `grep -m1 -o "marbletime=[0-9]*"` on the pulled ring must equal
   this build's `marbletime`; ring label `modem-pas-0404b-*`.
6. **NO PERSISTENT WRITES**: only `fastboot boot`; the only device writes are
   the same ring blocks every round already writes.

## Still-unproven gate, accepted for this round

`ownership_proven=false` from `verify/sensor-modem-0404/memory-gate.txt`. The
call being made is the same class as the ADSP PAS 1 init that already works, and
it is followed by SHUTDOWN, but ownership of the `0xf5000000` carveout is still
not proven. This round is authorized as one RAM-only diagnostic boot.

## Round 1 negative evidence

- `logs/ring-modem-pas-0404-ci534.txt`, 2,207 lines, `marbletime=1797964800`
- line 161: `MARBLE FIXED1: profile=m1-fixed cpus=8 serial=3 …`
- `MARBLE CFG1:` count 0, `PASQ0404` count 0, last line `MARBLE GLINK: PSCI SYSTEM_RESET`
- boot-args carried `marblemodempas=1` and no `marblecfg`
