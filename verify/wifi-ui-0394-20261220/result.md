# 0394 launch result

Date: 2026-12-20.

## Handoff

The final read-only Recovery preflight passed on serial `2aa26095`:
product `marble`, expected userdata geometry, HFSX `HX`, 4096-byte allocation
blocks, and 4,194,304 total blocks. `device_writes` was false. The exact image
matched SHA-256
`1301e7a00cd1fbcfdcf3c5f126f0cbbfcc9a3b07eeb9a4691a7804ae2691f947`.

The authorized RAM-only `fastboot boot` was executed once. Sending and Booting
both returned `OKAY`; total handoff time was 2.945 seconds. No flash or
partition-write command was used. The image is a KEEPALIVE boot; the operator
later reported that the device had returned to Recovery.

## Runtime and visual result

After the operator reported that the device had returned to Recovery, a second
read-only preflight passed with the same product and userdata geometry
([`preflight-recovery-after-boot.json`](preflight-recovery-after-boot.json)).
The post-boot ring was collected at
[`ring-wifi-ui-0394-20261220.txt`](../../logs/ring-wifi-ui-0394-20261220.txt)
(raw SHA-256
`c480d7fcb4b529598f858bbedf7a31ac7ece22ba524e21f1aeef9eabcc3e47a6`).
Its single `MARBLE CFG1` record is `marbletime=1797768770`, matching this
candidate.

The DPU record is `mode=1 ready=1 reason=0 pipes=0x1 flush=0x1
slot=10371072 ctx=1`. The ring contains five `MARBLE FB DPU1: flip=` records,
with the last logged counter at 300, and no latch-timeout record. Thus the
page-flip path became ready and ran; this does not establish that the visible
output is correct.

The framebuffer telemetry supplies a concrete cadence concern. At
`ok=360`, `MARBLE FB COST1` reports `avg_us=44680 max_us=85203 over16=360
gap50=292`; the configured rate was 30 Hz, but `MARBLE FB RATE1` windows show
only about 13–15 successful copies per second. One `maxgap_us=4068685`
(4.07-second) interval spans a logged framebuffer `off=1` then `off=0` /
`WAKE1` transition, and `UI LIVE1` frame age reaches 3943 ms there. This is
strong evidence of a separate copy/present cadence and wake gap, but it does
not prove the cause of the operator's reported spatial black gap.

The operator reports that the black gap still appears during the normal UI
workload. The visual criterion therefore failed: 0394 did not resolve the
reported display defect, despite DPU readiness and flips. No cause is inferred
for the visual artifact from this result, and the one-shot image must not be
retried. The measured copy/present cadence is the clearest lead for a
read-only follow-up analysis before designing a new candidate.
