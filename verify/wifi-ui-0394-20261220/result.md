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
partition-write command was used. The image is a KEEPALIVE boot and remains
running in iOS.

## Pending evidence

This handoff alone does not prove that the DPU page-flip path became ready or
that black tearing was resolved. The operator should exercise normal scrolling
and dragging and report whether tearing remains. After returning the device to
Recovery, collect the ring and accept it only if its `MARBLE CFG1` identity is
`marbletime=1797768770`. Do not retry this image.
