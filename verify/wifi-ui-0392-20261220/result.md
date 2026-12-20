# 0392 operator result and ring

Date: 2026-12-20. The one-shot KEEPALIVE boot is consumed; do not retry it.

## Handoff and identity

At 15:21 CST the frozen image was handed off once with `fastboot boot`.
Sending/Booting were both `OKAY`, 2.990 seconds total, with no flash or
partition writes. The operator later reported the phone had been restarted;
Recovery ADB was available and the ring was pulled from the read-only Recovery
environment.

The ring identity matches exactly: `marbletime=1797750729`. It contains
`SWEETLOG total=382994 / seq=611` and 382,994 bytes of decoded records. The
preflight counters were `644363/2058`; SWEETLOG counters reset per kernel boot,
so the smaller post-boot values do not imply stale data.

## Battery GLINK mapping

The new `MARBLE BATT MAP1` witness appeared 39 times. It proves that the cached
USB-online state changed in both directions during the run:

- line 3208: `usb=0 status=2 ext=0 charging=0` after unplug;
- line 4562: `usb=1 status=1 ext=1 charging=1` after reconnect.

Thus the 0390 concern that USB-online always latched at 1 was not reproduced in
this run. Battmgr state-to-flag mapping has a positive runtime witness. The
operator did not report whether the visible battery/charging indicator agreed,
so the user-facing indicator is not yet a pass.

The signed current is less settled. While the same connected/charging state
(`usb=1 status=1`) was reported, raw current crossed zero: for example line
1512 has `raw_ma=282 ma=-282`, while line 1933 has
`raw_ma=-821 ma=821`. The code's sign inversion therefore also changes sign
across those samples. This can reflect net battery current changing direction
under system load even while external charging is enabled; this log alone
cannot decide whether the published amperage is correct. Do not infer charging
from the current sign.

## Responsiveness and display

The operator clarified that “反映很慢” means the device responds slowly around
charger insertion/removal, not that it was uniformly slow throughout the run.
The ring has one objective long UI/frame pause in the unplugged interval near
the later reconnect:

- the last sampled battery state before the pause was `usb=0` (line 4499);
- `MARBLE UI LIVE1` then reports no new swap past `id=2292`, with frame age
  rising through 1,823, 2,824, 3,824, and 4,858 ms (lines 4490–4531);
- line 4539 reports a 6,002,976-us sampling window with only 15 copies and a
  maximum copy gap of 5,345,394 us;
- after that window, the UI resumes at a new swap id, and the next battery
  witness reports `usb=1 status=1` (line 4562).

This is temporally consistent with the operator's report, but the ring cannot
pin the physical plug/unplug instant within the poll interval or prove that
battery notification handling caused the pause. The battery source polls every
3 seconds, and XNU's `IOPMPowerSource::updateStatus()` notifies clients when
properties change; both are worth auditing, but no causal fix is claimed yet.
The same interval also contains repeated userland crash records, including a
Books widget missing `BookCore` and `dasd` termination. Those are nearby
competing evidence, not a proven cause.

Black tearing remains present per operator report. `FB STAGE enabled=1` proves
offscreen composition is active, but it still copies the completed frame into
the single active scanout buffer. It is not a DPU page flip. The ring's GPU
lock samples stay below 1 ms around the pause, so there is no evidence here of
a long GPU-lock hold explaining either the multi-second responsiveness gap or
the persistent scanout tearing.

## Next offline work

1. Audit the battery publish/notification path and add monotonic timing around
   the battery poll and `updateStatus()` so a later candidate can distinguish
   delayed polling, notification work, and unrelated backboard/frame stalls.
   Keep the USB/status mapping unchanged unless that audit or a user-facing
   observation contradicts it.
2. Keep display tearing separate: a real fix requires a safe marble DPU
   front/back scanout ownership and latch/page-flip path, not another CPU copy
   optimization.
3. No further device action is needed to collect this result. Any next boot
   requires a new frozen candidate and preflight; it would consume Wi-Fi
   95/120 and GPU 253/300.
