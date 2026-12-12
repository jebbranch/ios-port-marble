# IOAudio2 mapped-PCM probe · 2026-12-13

## Scope

One RAM-only `fastboot boot` to test the IOAudio2/mediaserverd mapped-buffer boundary.
This candidate is probe-only: no `marblebringup=2`, no HAL/legacy plugin route, no AudioReach
submission, no amplifier access, and `marblegpu=0`. The old AudioServerPlugIn /`/dev/marble-speaker`
path is explicitly out of scope.

## Frozen candidate

| Item | Value |
|---|---|
| Image | `images/audio2-probe-20261213.img` |
| SHA-256 | `0dee2a7df9519d24fda4d6053478674611e665e75448d719ac19304281144b79` |
| Kernel SHA-256 | `0ca1d510fa81521aab0fd18ef30621bbe23d78710da5753390953c23dd886855` |
| `marbletime` | `1797098781` |
| Cmdline length | 491 bytes (limit 590) |
| Key args | `cpus=8 marbleprelink=1 marbleaudioprobe=1 marblebringup=0 marblelisten=0 marblebatt=0 marblegpu=0 marblebufs=30 marblereboot=1` |
| Forbidden args checked | `marble-audio=3`, `marblehalstream`, `marbleamp*`, `marbletdmclk*` absent |
| Pre-boot local gate | full local XNU build passed; unique CNTP instruction replaced; all ten payload segments match; three new markers each occur once |

## Execution

1. Preflight recorded: serial `$SERIAL` is Android (`sys.boot_completed=1`); userdata HFSX
   header is at corrected partition-relative 4 KiB block `53529600`, signature `HX`, block size
   `4096`, total `4194304`, free `431566`. The pre-ring is `marbletime=1797084930`,
   `total=164093`, `seq=337`, matching the previous check2 image; no IOAudio2 probe markers.
2. Run exactly one `fastboot boot images/audio2-probe-20261213.img`. Do not use `flash`, `erase`,
   `format`, GPT edits, or other persistent writes.
3. Let iOS start. If the settings UI is available, trigger only one short volume-preview event;
   do not open Music or ringtone settings (known to crash) and do not start a long audio session.
4. Allow the cmdline-enabled `marblereboot=1` reset to return the device to Android. Pull the ring
   promptly and accept it only if its `marbletime` equals `1797098781` and counters advance.
5. Keep the AW88266 amplifier off. Do not infer audibility or AudioReach delivery from this probe.

## Pass / diagnostic outcomes

The mapping boundary passes only if the identity-matched ring shows all of:

- `MARBLE AUDPROBE: gate flag=1` and the Speaker service registered;
- `IOAudio2DeviceUserClient` activity attributable to `mediaserverd`;
- a request/acceptance for exactly stream type `0x100000c8` (stream 200), with the 512-frame,
  2048-byte shared descriptor;
- on stream deactivation, the `MARBLE AUDIO2 PCM: stop ...` witness reports `nonzero > 0` and
  `peak > 0`.

No `0x100000c8` request, or a zero witness, is a diagnostic result—not a pass and not evidence
that the amplifier is merely off. Even a nonzero stop witness proves only that mediaserverd
populated the IOAudio2 mapping; it does not prove correct period ownership, AudioReach submission,
DSP consumption, amplifier clocking, or audible sound. Those remain separate gates.

If the ring identity is stale, the kernel panics/hangs, or the device does not return to Android,
stop the test; do not retry or alter the legacy audio implementation in this round.
