# 0393 charging-response timing result

Date: 2026-12-20.

The exact image in the frozen criteria passed the final read-only Recovery
preflight: product `marble`, HFSX `HX`, 4096-byte blocks, 4,194,304 total
blocks, 367,268 free blocks, and pre-ring `382994/611`. No device write
occurred during preflight.

At 16:11 CST, `scripts/boot_interactive.sh` was run once. Recovery transitioned
to the bootloader; `fastboot boot` sent 120,032 KB and reported Sending `OKAY`
in 2.813 seconds and Booting `OKAY` in 0.108 seconds, 2.955 seconds total.
This was RAM-only; no flash or partition operation occurred. The image is
KEEPALIVE. The operator later reported about five seconds of sluggish response
and that the device had rebooted.

The recovered ring is
[`ring-wifi-ui-0393-20261220.txt`](../../logs/ring-wifi-ui-0393-20261220.txt).
Its `MARBLE CFG1` identity is `marbletime=1797753997`, matching the candidate.
The image was booted once; do not retry it.

## Battery timing and charger transitions

The ring contains 49 `MARBLE BATT TIME2` records. Poll-start gaps ranged from
3,000,331 to 3,466,418 us (mean 3,010,909 us); samples around charger
transitions stayed close to the nominal 3,000,000-us interval. Full
poll-plus-publish duration ranged from 39 to 1,037 us. The measured
`IOPMPowerSource::updateStatus()` call ranged from 0 to 638 us.

The sampled state changed from connected/charging at `t_us=182606995` to
disconnected/not charging at `t_us=185608139`, remained disconnected at the
next two polls, then returned to connected/charging at `t_us=194611910`.
Around those observed transitions, `UI LIVE1` continued to advance swap IDs;
reported frame ages remained roughly 1–100 ms. Thus this run confirms that the
battery source sees both charger states and shows no multi-second poll or
synchronous `updateStatus()` delay at either sampled transition.

There is a separate renderer pause near the end of the ring: swap ID 1425 stops
advancing while `UI LIVE1` frame age rises from 81 ms to 1,082 ms and then
2,084 ms. The battery remains `usb=1 status=1 charging=1` in the adjacent
polls (`t_us=203615615` and `206616941`), so this pause is not aligned with a
sampled charger-state change. The ring ends before the frame resumes, so it
cannot establish whether this was the operator-reported ~5-second pause.

## Conclusion

0393 does not support the battery poll or the synchronous
`updateStatus()` call as a multi-second bottleneck. It also does not establish
the cause of the operator-reported charging-related sluggishness: physical
plug/unplug instants are only bounded by the 3-second polling interval, and
the late frame pause occurred while the sampled charger state stayed
connected. Nearby userland crash records are competing context, not causal
proof.

Do not change the battery state mapping based on this run. If the visible
status-bar charging indicator itself is still delayed, the remaining
unmeasured boundary is downstream UI/client handling after power-source
publication. Keep that separate from the independent black scanout tearing,
which this timing-only candidate did not address. This launch consumes the
combined budget slot: Wi-Fi 95/120 and GPU 253/300.
