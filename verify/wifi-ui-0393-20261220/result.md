# 0393 launch handoff

Date: 2026-12-20 16:11 CST. This is a launch record only; the operator test and
post-run ring remain outstanding.

The exact image in the frozen criteria passed the final read-only Recovery
preflight: product `marble`, HFSX `HX`, 4096-byte blocks, 4,194,304 total
blocks, 367,268 free blocks, and pre-ring `382994/611`. No device write
occurred during preflight.

At 16:11 CST, `scripts/boot_interactive.sh` was run once. Recovery transitioned
to the bootloader; `fastboot boot` sent 120,032 KB and reported Sending `OKAY`
in 2.813 seconds and Booting `OKAY` in 0.108 seconds, 2.955 seconds total.
This was RAM-only; no flash or partition operation occurred. The image is
KEEPALIVE and the phone is left running iOS for the operator test.

Candidate identity is `marbletime=1797753997`. No post-run ring has been read
yet, so this document makes no claim about whether battery notifications
caused the observed response delay. Repeat the same screen workload around
charger connect/disconnect and return the device to Recovery. Then read the
matching ring to compare `MARBLE BATT TIME2` `gap_us` / `update_us` with
`FB RATE1` and `UI LIVE1`.

This launch consumes the next combined budget slot: Wi-Fi 95/120 and GPU
253/300. Do not retry this image.
