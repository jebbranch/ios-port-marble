# 0405 · MPSS authenticated, automatic reset missing

**Overall FAIL under the [frozen criteria](criteria.md).** The PAS4 sequence
passed. Recovery returned, but no automatic reset was recorded. The boot
script's exit code alone cannot establish this criterion. No repeat was run.

One RAM-only `fastboot boot` of [CI #541](build.md) used `marbletime=1797981600`.
The local replay, profile tests, strict Clang ASan/UBSan harness and static
preflight were rerun. The regenerated image report matched the frozen report
byte for byte. The [Android check](device-before-android.json) and repeated
[Recovery check](device-preflight.json) agreed on HFSX and the previous ring.

| Ring lines | Observation |
| --- | --- |
| 162–164 | PAS4, INIT and MEM_SETUP both returned `ret=0 r1=0 r2=0`. |
| 165–194 | All 30 PT_LOAD records matched the frozen index, address, destination, file and memory sizes in order. |
| 195–196 | AUTH_AND_RESET returned `ret=0 r1=0 r2=0`. The caller kept MPSS released. |
| 223–224, 475 | The ADSP worker logged disabled and exited. The boot line contains `marbleadsp=0 marblereboot=1` as separate selectors and the expected time. |
| End | UI/GPU heartbeat, no PSCI reset. No XPU, abort, SMMU fault, panic or FAILSHUT. |

[Sanitized excerpt](ring-excerpt.txt) · [Scored result](ring-verdict.json) ·
[Post-boot Recovery check](device-after.json). The local 187,167-byte log
`logs/ring-modem-pas-0405-ci541.txt` matches the raw SWEETLOG data at sequence 199.
SHA-256 `b17c500942f9ca97472a737fb5196b11247b9a3b579aab7f5cde60e1a3d53380`.
HFSX geometry remained valid. Free blocks went from 380,208 to 379,176
(1,032 fewer 4 KiB blocks). The kernel writes its existing root and diagnostic
ring. No flashing or modemst/persist operation was performed. Modem budget
is **5/500**.

## Why automatic reset failed

In the CI #541 source, `marble_adsp_thread` exits at the disabled branch
before the only `marble_glink_probe()` call. The GLINK reset tail is unreachable
with ADSP disabled. The separate read-only PAS query was off, and this kernel
has no embedded Wi-Fi reset marker. The preflight verified a boot flag without
verifying its execution path. The ADSP message `disabled (marbleadsp=1)` is
an enablement hint. It does not override the boot line. The corrected scorer
recognizes whitespace-delimited arguments and still rejects conflicting values.

The success message is emitted immediately after AUTH. It establishes
authentication and release only. There was no remote ready observation,
sustained execution check, network registration or signal measurement.
Low metadata ownership at `0xf5000000` remains unproven. The next candidate
isolates reset behavior while preserving the PAS sequence and disabled ADSP.
