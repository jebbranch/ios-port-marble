# 0406 single-boot handoff

The source thread `01a2a1c4-ba55-7d23-bfb4-68238dec40bf` ended with the
operator's instruction to boot. That turn failed before executing any tools.
The continuation carries that authorization forward for one RAM-only boot
of the frozen CI #542 candidate. Do not repeat this run.

The current image and all static fields reproduce
[static-preflight.json](static-preflight.json) byte for byte. The strict
Clang and ASan/UBSan lifecycle harness passed, including all 36 worker
dispatch cases. All 12 ring scorer tests passed. The existing
[criteria](criteria.md) are unchanged.

Both [Android](device-before-android.json) and
[Recovery](device-preflight.json) read-only checks report HFSX `HX`, 4 KiB
blocks, 4,194,304 total blocks and 379,176 free blocks. The previous ring is
187,167 bytes at sequence 199, matching the 0405 postcheck.

Use label `modem-pas-0406-ci542`. The expected identity is
`marbletime=1798008600` and the image SHA-256 is
`3332da6cb598c6217288f128fe3b17d3c83811a2fc4fdffc1b3fb40d1d872cf9`.
After one successful boot command, modem budget becomes 6/500. Wi-Fi and
GPU counters stay unchanged. Observe return separately from the PSCI
request, preserve the raw ring locally, and record the HFSX postcheck.

The existing low metadata address ownership limitation remains unresolved.
This run tests the independent reset path after the unchanged PAS4 sequence.

This handoff records the preboot state. The completed [result](result.md)
uses the operator's clarification that automatic return to Android or
Recovery passes. The host observed Android, and the operator confirmed no
phone operation during the run.
