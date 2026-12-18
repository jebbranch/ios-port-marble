# Touch IRQ + GPU + Wi-Fi + audio · 0385 one-shot criteria

Date: 2026-12-18

## Frozen candidate and scope

One interactive RAM-only launch, then hand the device to the operator for the
short test. This reuses the 0384 kernel and board firmware; it changes the
effective Wi-Fi supplicant setting, installs the updated MarbleAudio HAL, and
shortens the ADSP startup wait. GPU and touch remain enabled. Baseband is out
of scope.

| Item | Frozen value |
|---|---|
| Branch / source commit | `touch/foxlinne-interrupt` / `5713e1e` |
| Image | `images/touch-gpu-wifi-audio-0385-20261218.img` |
| Image size | 122,875,904 bytes |
| Image SHA-256 | `5d8fa4806352d00083a9d2e45e688727fe87c47d0713ce89d4802cc4d7f3280a` |
| Kernel SHA-256 | `1629a414b2e13e1f2668964a3dfd90008540a1cb92fe6c23ec7f2ba0d22ee1eb` |
| `marbletime` | `1797600519` |
| Boot line | 588 bytes; maximum 590 |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |
| RAMDisk | 39 entries, 91,997,932 bytes |
| Device | `<your-device>`, product `marble` |
| Shared boot budget before launch | Wi-Fi 84/120; GPU 242/300; one launch maximum |

The boot line was parsed from the candidate image itself. The build-output
directory has no verified `image.log`, and its `cmdline.txt` is stale
(`marbletime=1797599663`, versus this image's `1797600519`). Its relevant
values are:

```text
marblecfg=m1 marbleglink=1 marblei2c=1 marblebufs=30
marbleprelink=1 marblegpu=2 marblegpudelay=20000 marblemetal=1 marblefb_hz=30
marble-audio=3 marbleaudioinstall=1
marblewifi=3 marblewififw=3 marblewifimhi=30 marblewifidrv=4
marblewifinet=1 marblewifitouch=1 sweetwpa=1 marbleadspdelay=3000
```

`marblewifireside` is omitted to fit the boot-line limit; the runtime's
effective default is zero, meaning no automatic Wi-Fi residency timeout.
`marblecfg=m1` remains unchanged; explicit `sweetwpa=1`, `marbleglink=1`, and
`marblei2c=1` override its defaults for this run. The expected CFG1 witness is
therefore `cfg=m1 ... glink=1 i2c=1 ... wpa=1`.

## Payload and persistent-write boundary

- The image includes the updated arm64 iOS HAL executable
  (`MarbleAudio`: 87,408 bytes, SHA-256
  `6cb5f57df242f194e74eb7935eb0b25527d3b48e65385be9dec9d86186deca71`) and its
  plist. The executable name in the staged plist is
  `AppleAOPAudioPlugin`.
- GPU firmware, Wi-Fi firmware, ADSP firmware, and the matching 0384 prelink
  remain in the RAMDisk. The duplicate Metal installer payload, music, and
  ringtone are excluded; existing Metal files on the volume are relied on.
- `marbleaudioinstall=1` will replace the existing
  `/System/Library/Audio/Plug-Ins/HAL/AppleAOPAudioPlugin.driver/AppleAOPAudioPlugin`
  and its `Info.plist` through the kernel VFS installer before launchd starts.
- `sweetwpa=1` will stage `/usr/libexec/sweetwpa`,
  `/usr/libexec/sweetwpa.conf`,
  `/System/Library/LaunchDaemons/org.sweet.sweetwpa.plist`, and a loader shim
  at the first supported loader path. It preserves the current loader as
  `<loader>.real` only if that backup does not already exist. It also increments
  `/usr/libexec/.marbleboot`.
- These are deliberate persistent HFSX writes authorized for this run. They
  are separate from the only bootloader command, `fastboot boot`; no partition
  flashing, erasing, formatting, GPT, persist, or modemst operation is allowed.
- Immediately before freezing, read-only HFS inspection confirmed HX, 4096-byte
  allocation blocks, 4,194,304 total blocks, 387,560 free blocks, the existing
  HAL executable's 65-block extent, and a one-block `Info.plist`. No additional
  HFS allocation is expected. Read-only pre-boot copies of those target blocks
  and the catalog block are retained outside the git repository at
  `work/iphone-x-recon/artifacts/audio-wifi-0385-live-hfs-backup/`. Their
  manifest records physical blocks 53,985,490 (executable), 53,985,556
  (plist), and 53,724,020 (catalog); the original plist logical size was 937
  bytes. The backup bytes are not to be committed.

## Local validation

- Updated audio bundle built and ad-hoc signed for arm64 iOS 16; plist lint and
  exported factory checks passed.
- `AUDIO_TEST_OUT_DIR=/tmp/marble-wifi-audio-0385.1JcUv8/audio-test bash
  userland/audio/test.sh`: PASS, including the `-12 dB` headroom and preserved
  2,048-frame timestamp period.
- `python3 tools/test_wifi_wpa_service_host.py`: PASS (5 scenarios).
- `tools/test_wifi_embedded_bundle.py` was not completed: an earlier invocation
  omitted its required `--build` and `--xnu` arguments and only printed usage.
  This round reuses the 0384 kernel and does not change the embedded Wi-Fi
  archive.
- The optional `tools/stub_halbridge.py` check could not run because its source
  tree `work/chain-tree-halbridge/bsd/dev/marble_audio_bridge.c` is absent.
  This round changes the userspace HAL only; no kernel audio bridge source was
  changed.
- Candidate static audit: Android boot image v4; 588-byte line; required flags
  occur once; no timed-reset flag; raw kernel has one CNTP_CTL instruction and
  candidate kernel has the NOP at `0x580388`; all 10 kernel segments match;
  the eleventh segment contains the 39-entry RAMDisk; updated audio payload,
  GPU/Wi-Fi firmware, prelink, and touch markers match. Duplicate Metal/audio
  media payloads are absent.
- Kernel and touch sources are unchanged from the already-built and previously
  launched 0384 candidate. No new full XNU build was performed.
- An exploratory default `tools/ci_replay.sh` invocation was not a valid
  candidate check: it selected the unrelated `bsd/dev/marble_glink.c` and the
  stale `work/chain-tree` `audio/0293-halstream` branch, where the requested
  head file is absent. This did not change source or image inputs and is not
  counted as a code regression or a passing replay.
- The image has not yet been booted. The first-launch preflight must still
  match the frozen target identity and Recovery/HFS/ring state below.

## One-shot decision rules

Immediately before launch, read the device again. Require `<your-device>` to
report `marble` in Recovery; require HFSX `HX`, 4096-byte blocks, the recorded
userdata geometry, and a ring counter/sequence unchanged from the preflight
snapshot. Confirm the candidate SHA-256 still matches this table. If any check
differs, stop without booting and write a new criteria revision.

On the one authorized `fastboot boot`:

1. Touch passes only if the operator confirms taps and swipes and the ring
   shows the IRQ route/readback plus `interrupt=1` event-loop witness.
2. GPU/Metal is observed separately; record UI rendering, corruption, stalls,
   and crashes. Do not actively collapse GPU.
3. Wi-Fi must show the WPA station path starting, then be tested for scan,
   association, WPA2 handshake, DHCP/address, and real connectivity. A runtime
   marker alone is not a pass.
4. Audio: allow the shortened ADSP bring-up to finish, then test a brief sound
   at system volume no higher than 1/16. No long tone. Record boot-to-first
   audible sound separately from per-playback response latency and loudness.
   Stop if distorted or unexpectedly loud.
5. Do not retry this candidate. For a hard hang, stop and use the documented
   power-button recovery procedure.
