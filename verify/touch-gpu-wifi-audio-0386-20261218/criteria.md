# Touch IRQ + GPU/Metal + Wi-Fi + audio · 0386 one-shot criteria

Date: 2026-12-18.

## Frozen candidate and scope

One interactive RAM-only boot, then hand the device to the operator for one
short combined test. This candidate contains the corrected, signed Wi-Fi loader
shim and a freshly linked XNU kernel; it does not reuse the 0384/0385 kernel or
prelink. Baseband remains out of scope.

| Item | Frozen value |
|---|---|
| Branch / source commit | `touch/foxlinne-interrupt` / `9002f2d` |
| Image | `images/touch-gpu-wifi-audio-0386-20261218.img` |
| Image size / SHA-256 | 122,892,288 bytes / `401ec10bdb53cb5da827f59ea588971ebc02248628a16fbf5cd7ac0c41b0771b` |
| Patched kernel SHA-256 | `6c313dc75ded3aa3501b71e57aa9d64929935710b2425d372c11ffc365dd24d7` |
| Raw linked kernel SHA-256 | `4535646779dc1b57cfae7496ad248ed2dffcef38e387376566d3cfb8ba876c6d` |
| `marbletime` | `1797608617` |
| Boot line | 588 bytes; maximum 590 |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |
| RAMDisk | 39 firmware entries, 91,997,932 bytes |
| Prelink | 13 kexts; 391,107 relocations; zero uncatchable relocations |
| Device | serial `2aa26095`, expected product `marble` |
| Shared budget before launch | Wi-Fi 85/120; GPU 243/300; one launch maximum |

The complete boot line is embedded in the payload and copied to
[`image.log`](../../out/touch-gpu-wifi-audio-0386-20261218/image.log). Relevant
values:

```text
marblecfg=m1 marblebufs=30 marbleprelink=1
marblegpu=2 marblegpudelay=20000 marblemetal=1 marblefb_hz=30
marble-audio=3 marbleaudioinstall=1
marblewifi=3 marblewififw=3 marblewifimhi=30 marblewifidrv=4
marblewifinet=1 marblewifitouch=1 sweetwpa=1
marbleadspdelay=3000
```

There is no `marblereboot=1`. The boot line was parsed from the built payload,
has no duplicate keys, and is under the project’s 590-byte budget.

## Payload and persistent-write boundary

- The kernel and prelink were both built for this candidate. The kernel has
  exactly one `CNTP_CTL_EL0` instruction, at offset `0x584388`, replaced with
  NOP `1f2003d5`.
- The 69,568-byte `nw_station_shim_ios.bin` is ad-hoc signed with identifier
  `com.apple.launchd_cache_loader`, verifies with `codesign --verify --strict`,
  and its exact bytes occur once in the linked kernel. Its SHA-256 is
  `eeb30b616f9adae04bd72aef8a1b0f3b58165a152af920db4515deb419ddc514`.
- The RAMDisk includes WCN6855 firmware, GMU/SQE/ZAP GPU firmware, the matching
  20H392 prelink, and the updated MarbleAudio HAL. The HAL payload is 87,408
  bytes; the plist is 937 bytes and names `AppleAOPAudioPlugin`.
- Duplicate Metal installer payloads are excluded (`METAL_PAYLOAD=0`) because
  the user said Metal files already exist on the volume. GPU/Metal remains
  enabled with `marblegpu=2 marblemetal=1`.
- `marbleaudioinstall=1` replaces the existing HAL executable and plist before
  launchd. `sweetwpa=1` stages the WPA daemon, job, configuration and corrected
  loader shim, preserves the prior loader as `.real` if no backup exists, and
  increments `/usr/libexec/.marbleboot`. These are deliberate HFSX writes;
  they do not change the RAM-only `fastboot boot` boundary.
- No `flash`, `erase`, `format`, `set_active`, `oem`, GPT, `persist` or
  `modemst` operation is authorized or part of this plan.

## Local validation

- The full arm64 MARBLE kernel linked and installed. Its three Wi-Fi runtime
  symbols are present. The known `config_all` wildcard-export-list failure was
  removed by building with `MARBLE_XNU_IOS_TARGET=1`; the incremental
  `make install` then exited 0.
- Wi-Fi archive report: 111 wireless objects; zero missing imports, duplicate
  definitions or XNU collisions. The staged `marble_wifi_bundle.o` is
  byte-identical to the archive output. The real XNU BSD hook compiled in both
  embedded modes and linked against that bundle.
- `python3 tools/test_wifi_wpa_service_host.py`: 6 checks PASS, including exact
  payload coverage and loader signing identity.
- `AUDIO_TEST_OUT_DIR=/tmp/marble-wifi-audio-0385.1JcUv8/audio-test bash
  userland/audio/test.sh`: PASS. This validates the host contract, not audible
  output on the phone.
- Prelink build against `kernelcache-20H392.macho`: 13 kexts, 391,107
  relocations, zero uncatchable relocations, zero unresolved kernel symbols.
- Static image audit: Android boot image v4; 10/10 kernel segments match the
  patched kernel; the 11th payload segment matches the 39-entry RAMDisk; the
  embedded ADT RAMDisk address/size match that segment. Four touch/Wi-Fi/audio
  marker strings each occur once. Metal installer payload entries are absent.
- The older `tools/test_wifi_embedded_bundle.py` replay is not applicable to
  this current tree: its pinned `chain-tree-wifi` commit `80e5363` does not
  contain `bsd/dev/marble_wifi.c`. The current-source BSD compile/link check
  above was run against the exact patched XNU source instead.
- Full local artifact facts are recorded in [`build.md`](build.md) and
  [`static-preflight.json`](static-preflight.json).

## Read-only device preflight

Immediately before this freeze, `tools/audio_hang_preflight.py` passed with
`device_writes=false`: device `marble`, state Recovery, HFSX `HX`, 4096-byte
allocation blocks, 4,194,304 total blocks, 420,882 free blocks, and the expected
userdata geometry (start sector 24,858,624; size 470,183,896 sectors). The
pre-ring header was `total=46,599`, sequence `5`. Full snapshot:
[`preflight.json`](preflight.json).

Repeat that read-only preflight immediately before launch. Require the same
device/product, Recovery state, HFS signature/block geometry/partition
geometry, unchanged ring total/sequence, and this image SHA-256. If any differ,
stop and prepare a new criteria revision; do not launch this frozen image.

## One-shot execution and decision rules

After the immediate preflight passes, run exactly once:

```bash
SERIAL=2aa26095 bash scripts/boot_interactive.sh \
  images/touch-gpu-wifi-audio-0386-20261218.img
```

Only `fastboot boot` is allowed. Do not retry this image.

1. **Touch IRQ:** require `MARBLE MARBLE TOUCH: IRQ route=240
   gic=level tlmm=falling status=0`, readback satisfying `(readback & 7) == 3`,
   `event loop gpio21 interrupt=1`, and operator confirmation that taps and
   swipes work.
2. **GPU/Metal:** observe normal UI rendering/responsiveness and separately
   record initialization failures, corruption, stalls or crashes. Do not
   actively collapse the GPU.
3. **Wi-Fi:** require the WPA station path to progress, then test scan,
   association, WPA2 handshake, DHCP/address and real connectivity. A runtime
   marker alone is not a pass.
4. **Audio:** wait for ADSP bring-up; test only a brief sound at system volume
   no higher than 1/16. Do not play a long tone. Record boot-to-first-audible
   time separately from per-playback response and loudness; stop if distorted
   or unexpectedly loud.
5. If the device hard-hangs, stop and only advise holding the power button.
   Do not automatically reboot or retry.

If the session ends in Recovery, accept its ring only when
`marbletime=1797608617` matches this build and its ring counters advanced past
the preflight snapshot. Account this launch as Wi-Fi **86/120** and GPU
**244/300**.
