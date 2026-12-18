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

The operator reported that touch, GPU and other interactive behavior were
working, but Wi-Fi could not connect and audio started slowly and sounded quiet.
The device was rebooted to Recovery. Read-only preflight and ring collection
passed:

- Ring identity: `marbletime=1797592782`; `SWEETLOG` total=1,102,302,
  sequence=7,682. The ring window exactly matches its header.
- Wi-Fi profile witness: `MARBLE CFG1 ... wpa=0`; the kernel logged
  `MARBLE WPA: staging disabled` and `restore=0`. The Wi-Fi hardware/runtime
  did come up, and the ring contains 51 completed scans, but all six keyed
  self-join attempts failed with `join finished: result=5`. There is no
  `sweetwpa` station-daemon start in this session.
- Audio witness: the DSP audio framework became ready and the kernel logged
  six `MarbleAudio: output started` events. Of 175 sampled ring peaks, 16 were
  nonzero; the maximum was 114,360,320 / Q31 full scale (about -25.5 dBFS).
  This confirms the output path ran, but does not measure end-to-end acoustic
  latency or prove the waveform at the amplifier.
- Current preflight snapshot is in [`postflight.json`](postflight.json);
  product `marble`, ADB state `recovery`, HFSX `HX`. No device write occurred
  during log collection.

The Wi-Fi cause is confirmed from the active profile: M1's default `sweetwpa=0`
restored the original loader and deliberately skipped the station supplicant.
The next image will explicitly set `sweetwpa=1`, restoring the previously
validated WPA2-capable station-daemon path.

The audio implementation is Apple `mediaserverd`/CoreAudio on the iOS side,
but its HAL and hardware backend are project code: the HAL plugin writes
`/dev/marble-speaker`, which feeds Qualcomm ADSP/AudioReach and the AW
amplifiers. Its 2,048-frame timestamp/I/O period is about 42.7 ms at 48 kHz;
the DSP backend also keeps four 10 ms periods in flight. The HAL applies a
fixed -15 dB software headroom. The next image will use a 512-frame period
(about 10.7 ms) and -9 dB headroom, a bounded +6 dB level change that retains
9 dB digital headroom. The known cold-boot DSP/framework readiness time is
separate from this per-buffer latency and is not claimed fixed by these
changes.

When the operator ends the test and returns the phone to Recovery, read logs
without writing the volume and accept a ring only if its identity is
`marbletime=1797592782` with counters advanced from the preflight snapshot.
That identity-matched ring has now been collected. Keep each subsystem result
separate. If a future test hard-hangs, do not retry; the frozen criteria specify
the safe stop behavior.

## Budget accounting

This consumes one shared Wi-Fi/GPU boot attempt. Prior recorded counters were
Wi-Fi 83/120 and GPU 241/300; account this launch as Wi-Fi 84/120 and GPU
242/300. Do not count it again when collecting the ring.
