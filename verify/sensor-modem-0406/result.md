# 0406 · PAS4 lifecycle and independent automatic reset passed

**PASS under the operator-confirmed criteria.** Automatic return to Android
or Recovery satisfies the return requirement. The assistant's original
Recovery-only condition was an unsupported restriction and has been
corrected in the [criteria](criteria.md), repository rules and scorer.

The device returned to Android. The operator confirmed no phone operation
during this run. The host issued no reboot command after the single
successful `fastboot boot`. [Observed transition](boot-observation.json).

## Device evidence

One RAM-only boot used the [CI #542 image](build.md) with SHA-256
`3332da6cb598c6217288f128fe3b17d3c83811a2fc4fdffc1b3fb40d1d872cf9`.
Sending and Booting both returned `OKAY`. ADB became unavailable after boot
and returned as `device` about 138 seconds after the boot command started.
Android reported `sys.boot_completed=1` before the read-only postcheck.
This interval includes startup and return. It does not measure the worker's
15-second delay by itself.

| Ring lines | Observation |
| --- | --- |
| 162–164 | PAS4 begin, INIT and MEM_SETUP, both `ret=0 r1=0 r2=0`. |
| 165–194 | All 30 PT_LOAD records match the frozen segment indices, physical and destination addresses, file sizes and memory sizes. |
| 195–196 | AUTH returned `ret=0 r1=0 r2=0`, followed by the acceptance marker. |
| 221 | One complete ARM0406 marker with PAS4, ADSP off, reboot on, matching identity and `wait_ms=15000`. Its prefix shares a line with an ordinary concurrent audio message. |
| 1005 | One RESET0406 marker, at the end of the captured ring, requesting PSCI SYSTEM_RESET with the matching identity. |

The only visible identity is `marbletime=1798008600`. No XPU, abort, SMMU
fault, panic, failure shutdown or duplicate PSCI reset was found.
[Sanitized markers](ring-excerpt.txt) · [Scored verdict](ring-verdict.json).

## Readback

The Android [postcheck](device-after.json) passed with HFSX `HX`, 4096-byte
blocks and 4,194,304 total blocks. Free blocks changed from 379,176 to
405,156. The cause of that free-space change was not investigated.

The new SWEETLOG header is `total=79267/seq=15`. Ring totals and sequences
belong to this boot's ring and are not required to increase across resets.
The image identity establishes which run produced the log. The complete
4,198,400-byte raw region matches the header read during the postcheck,
and its decoded window matches the 79,267-byte text capture byte for byte.
[Capture checks and SHA-256 digests](capture-check.json).

All 13 scorer tests pass with both accepted return states and mismatched
postcheck controls. The real 0405 saved verdict reproduces byte for byte.
No kernel or image change was made to rescore this run.

The private raw and decoded captures remain local at
`logs/raw/ring-modem-pas-0406-ci542.bin` and
`logs/ring-modem-pas-0406-ci542.txt`.

## Scope and next gate

Modem budget is **6/500**. Wi-Fi remains **96/120** and GPU **254/300**.
This run used `fastboot boot` and the kernel's existing root/ring writes.
No flash, modemst/persist operation, live RMTFS, NV or radio test was run.

The independent reset path after the PAS4 sequence has now been exercised
successfully with ADSP disabled. This run does not observe MPSS ready,
sustained execution, registration or signal. Metadata ownership at
`0xf5000000` also remains unproven. The next separate gate is an actual
SMP2P ready observation and then the communication transport.
The completed 0406 run needs no repeat.
