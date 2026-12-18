# `@zus12873` audio / Wi-Fi reference review

Date: 2026-12-18

## Repositories reviewed

- `zus12873/UniXNU-sheng` and its upstream `UniXNU/UniXNU-sheng`: Xiaomi Pad 6S Pro
  (`sheng`, SM8550), with active iPadOS 27 work and earlier OS profiles.
- `zus12873/Ath12kWifi`: Linux ath12k/mac80211/cfg80211 on XNU with
  `wpa_supplicant`; sheng integration is WCN7850.
- `zus12873/unixnu-huanmeng`: recent audio timing plan and sheng device findings.
- `UniXNU/UniXNU-sheng#162`: audio volume, mixing and amplifier-path changes.

These are useful implementation references, not drop-in board drivers. Our target is
marble / SM7475 / WCN6855 / iOS 16.7.16, with AW882xx amplifiers and an ADSP/AudioReach
backend; sheng is SM8550/WCN7850 and its audio board has CS35L43 amplifiers. Do not
copy its PCIe/MSI/DMA mappings, amplifier register setup, firmware paths or OS-specific
CoreAudio patch as-is.

## Audio findings

- The sheng record reports a measured host-clock mismatch: CoreAudio used a 24 MHz
  host-clock constant while the board timer ran at 19.2 MHz. Its reported consequence
  was roughly 25% late I/O cycles and stuttering; after changing the shared-cache
  constant, the record reports 4,822/4,843 cycles in the 15–25 ms range and zero late
  periods. This is a strong diagnostic lead for marble, not proof that marble's iOS 16
  CoreAudio has the same constant or defect.
- That implementation also measures output write-ahead, current-time skew, cycle
  intervals, silence/late periods and the actual DSP lead. The transferable action is
  to measure those values on marble before changing its scheduler clock or timeline.
- Its HAL notes that `ZeroTimeStampPeriod` must exceed the safety offset plus an I/O
  cycle; one 8,192-frame experiment produced no I/O. Thus a smaller timestamp period is
  not automatically lower-latency. Keep marble's last-tested 2,048-frame period until
  its I/O cycle and actual lead are measured. The proposed 512-frame value was not
  built or tested and is not retained.
- PR #162's smooth volume curve, bounded gain slew and dithering address slider
  behavior and signal quality; they are not a substitute for diagnosing host-clock or
  backend queue latency. Marble currently converts S16 input to PCM32, so the PR's
  16-bit output dither is not directly applicable. Do not copy its CS35L43/Dolby DAP
  gain values to the AW882xx path.
- For the current audibility test, change only the fixed software headroom from
  `-15 dB` to `-12 dB` (+3 dB, about 1.41x signal amplitude) and retain the existing
  digital margin. This is a conservative level step, not a claimed acoustic-SPL result.

## Wi-Fi findings

- Ath12kWifi's most reusable design ideas are explicit association completion and
  timeout handling, keeping the supplicant state machine intact, and separating scan,
  association, key installation and data-path evidence.
- Its driver and board integration target a different chipset generation. Marble's
  current failure is already localized: the active M1 profile sets `sweetwpa=0`, so it
  restores the original loader and deliberately does not start the station daemon.
  Use marble's own previously validated `sweetwpa=1` station path; do not replace its
  WCN6855/PCIe/MSI implementation with Ath12kWifi.

## Marble's separate cold-start delay

- The exact 0384 ring says `MARBLE ADSP: waiting 60000 ms before Q6 bring-up`;
  `marbleadspdelay` was omitted, so XNU used the 60-second default. Earlier marble
  records estimate roughly another 40 seconds to load the ADSP firmware partitions
  before the graph is ready. This is a concrete boot-to-audio delay, separate from
  per-sound scheduling latency.
- A prior marble/GPU recipe used `marbleadspdelay=3000` while delaying GPU startup to
  20 seconds. That demonstrates a shorter ADSP delay was tried, but it does not prove
  the same overlap is safe with the 0384 GPU delay of 2 seconds.
- `sweetwpa=1` would grow the current 577-byte boot line to 588 bytes; adding a
  `marbleadspdelay` argument would exceed the 590-byte cap. If the user confirms the
  complaint is boot-to-first-sound, use a new boot profile (preserving `m1`) or a
  safely shortened flag set, then freeze the profile's effective values in the
  criteria. Do not claim per-sound latency is fixed by shortening boot delay.

## Current local state

- `userland/audio/marble_audio_plugin.c`: headroom is now `0.2512f` (`-12 dB`); timestamp
  period remains `2048` frames (`42.7 ms` at 48 kHz).
- `userland/audio/test_host.c`: test expects the `-12 dB` headroom and preserved period.
- `AUDIO_TEST_OUT_DIR="$(mktemp -d)" bash userland/audio/test.sh`: PASS.
- No new image has been built or booted from this review. The clock mismatch remains a
  diagnostic hypothesis to verify on marble before changing CoreAudio's shared-cache
  constant or reducing the timestamp period.

## References

- [UniXNU-sheng board README](https://github.com/UniXNU/UniXNU-sheng)
- [Ath12kWifi README](https://github.com/zus12873/Ath12kWifi)
- [Sheng audio HAL](https://github.com/UniXNU/UniXNU-sheng/blob/main/hal/ShengAudioPlugIn.c)
- [Sheng audio enhancement results](https://github.com/UniXNU/UniXNU-sheng/blob/main/reports/sheng-audio-enhancement.md)
- [UniXNU-sheng PR #162](https://github.com/UniXNU/UniXNU-sheng/pull/162)
- [Recent audio clock/scheduling plan](https://github.com/zus12873/unixnu-huanmeng/blob/main/docs/superpowers/plans/2026-11-30-cd77-cd78-audio-m2v-scheduling-plan.md)
