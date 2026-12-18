# Touch IRQ + GPU + Wi-Fi + audio · run result

## Launch

- Date: 2026-12-18
- Frozen criteria: [`criteria.md`](criteria.md), commit `dba17f4`
- Image: `images/touch-gpu-wifi-audio-0384-20261218.img`
- Image SHA-256: `428ae2e6292a2c7ac476fd4ef0b8b27361b6d839690e22722248b6169c089f90`
- `marbletime=1797592782`; command line 577 bytes; KEEPALIVE, no timed reset.
- Preflight: product `marble`, ADB `recovery`, HFSX `HX`, 4096-byte blocks,
  4,194,304 total blocks, 380,581 free blocks; pre-ring total=355,956,
  sequence=292. See [`preflight.json`](preflight.json).
- Exactly one `SERIAL=2aa26095 bash scripts/boot_interactive.sh
  images/touch-gpu-wifi-audio-0384-20261218.img` invocation.
- Script transitioned the device from recovery to bootloader and issued only
  `fastboot -s 2aa26095 boot <image>`. `Sending 'boot.img'` and `Booting`
  both returned `OKAY`; fastboot reported total 2.993 seconds. No flash or
  other partition-write command was issued.
- The boot script reported the image handed over. This is a KEEPALIVE image;
  no automatic reset or ring collection is expected. The operator now has the
  device for the authorized interactive test.

## Device outcome

Pending operator observation. No on-device claim is made yet for IRQ delivery,
touch response, GPU/Metal rendering, Wi-Fi scan/connectivity, audio plugin load,
PCM, or audible output.

When the operator ends the test and returns the phone to Recovery, read logs
without writing the volume and accept a ring only if its identity is
`marbletime=1797592782` with counters advanced from the preflight snapshot.
Keep each subsystem result separate. If the device hard-hangs, do not retry;
the frozen criteria specify the safe stop behavior.

## Budget accounting

This consumes one shared Wi-Fi/GPU boot attempt. Prior recorded counters were
Wi-Fi 83/120 and GPU 241/300; account this launch as Wi-Fi 84/120 and GPU
242/300. Do not count it again when collecting the ring.
