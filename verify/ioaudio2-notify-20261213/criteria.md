# IOAudio2 notification and VM-map probe · 2026-12-13

## Scope and one-run limit

Run at most one RAM-only `fastboot boot` of the candidate below. The purpose is to
verify the missing IOAudio2 connection prerequisite and the kernel's real
`createMappingInTask` result—not to test AudioReach, output ownership, acoustic
output, or the earlier AudioServerPlugIn/`/dev/marble-speaker` path.

The user-authorized automatic reset is provided by `marblereboot=1`. Do not use
`flash`, `erase`, `format`, GPT edits, or a second boot. The AW88266 amp, I2C,
GLINK graph, legacy audio, GPU, and listen paths remain disabled.

## Frozen candidate and local gates

| Item | Value |
|---|---|
| Image | `images/audio2-notify-0369-20261213.img` |
| Image SHA-256 | `e735baa83e60d3164146ac3fd8340c3e681a2438172b4537037f7501cf35c249` |
| Raw kernel SHA-256 | `453e0693b8f38f951e604dabc7daeea86b61b81d95628420fa7425f57123f1d7` |
| Patched kernel SHA-256 | `f844b3d42a07d19318b8abfc86d3fcc47d899d908cf753facbaeceb2fcdfd45d` |
| `marbletime` | `1797142739` |
| Cmdline | 573 bytes (590-byte maximum) |
| Isolation args | `marbleglink=0 marblebringup=0 marblelisten=0 marblebatt=0 marblegpu=0 marblei2c=0 marbleamp=0 marbleaudioinstall=0 marblemetal=0` |
| Reset/probe args | `marbleaudioprobe=1 marblereboot=1 marbleadspdelay=120000 marblebufs=30` |
| Build | Full local XNU build ended with `done building xnu`; exactly one CNTP_CTL instruction was replaced with NOP. Ten kernel segments, 30 RAMDisk entries, and 391,107 prelink relocations were verified. |
| Host test | `python3 -I tools/test_audio2_probe.py <dxb>/xnu` passed patch replay, 18 isolation combinations, strict notification/map stubs, ownership/lifetime, type filtering, and VM outcome checks. |

Preflight is recorded in `preflight.json`: normal Android (`sys.boot_completed=1`),
correct `marble` device identity, HFSX `HX`, 4096-byte blocks, 4,194,304 total
blocks, 429,605 free blocks. The pre-run ring is `marbletime=1797098781` (the
previous probe) and is not valid evidence for this candidate.

## Public implementation comparison

The public `Chengdong-Yu/pong-power` source at commit
`c37179ed12ba7f981b2b088aea482b969085eb84` contains a native `IOAudio2Device`
adapter in `PongIOAudio2.h`: its user client accepts notification type 0,
returns retained status/ring descriptors for its expected memory types, and
uses IOAudio2 rather than the legacy plugin for that endpoint. It is an
architecture reference, not a patch to transplant: that project targets
Pong/SM8475 and a newer CoreAudio/XNU build; its stream ID and status-page
contract differ from this iPhone-X-userland 20H392 target. The implementation
details needed to consume committed PCM must be re-derived for 20H392.

The AppleWiki IOAudio2 notes and the 20H392 kernelcache analysis recorded in
`docs/handoff/ioaudio2-protocol.md` agree on the stream map type:
`0x10000000 + streamId`; this device's Speaker stream 200 therefore requests
`0x100000c8`. The immediate failure being tested is distinct: the inherited
XNU notification registration returns `kIOReturnUnsupported`, while 20H392
CoreAudio's open path attempts notification registration before mapping.

## Execution and ring acceptance

1. Re-run the read-only preflight immediately before starting. Stop if the
   device is not the expected Android `marble`, its HFS signature/geometry is
   wrong, or the candidate digest has changed.
2. Execute exactly one `fastboot boot` for the frozen image, with the device
   serial supplied only to the local command (never committed to evidence).
3. Let the 120-second delay and `marblereboot=1` complete. If the phone hangs,
   fails to return, or no fresh ring can be obtained, stop; do not retry.
4. Accept a pulled ring only if its `marbletime` is exactly `1797142739` and its
   counters advance. A stale ring is not a result.

## Decision rules

The notification prerequisite passes only when the identity-matched ring shows
`uid=Speaker`, `pid=30`, notification `type=0`, and `rc=0`.

The actual mapping gate passes only when both the exact stream descriptor request
(`type=0x100000c8`) and the post-`mapClientMemory64` witness for target PID 30
show `ok=1` with nonzero mapped bytes. The expected descriptor payload is 2048
bytes, but the VM mapping may be page-rounded; do not require the reported map
size to equal 2048.

PCM is a separate observation: `nonzero > 0` and `peak > 0` in the stop snapshot
would show that the client populated the mapped buffer. A successful VM map with
a zero snapshot means mapping passed but PCM production did not; it is not an
AudioReach or audible-output result. No stream request after successful
notification is a route/open diagnostic, not a mapping pass. An `ok=0` map is a
mapping failure. In all outcomes, amp and legacy paths stay disabled, and there
is no automatic retry.
