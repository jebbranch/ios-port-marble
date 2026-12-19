# Wi-Fi vs MarbleAudio CB74 isolation · 0389 one-shot criteria

Date: 2026-12-19. Branch: `interrupt`.

## Candidate and single-variable change

0388 proved that the current boot's MarbleAudio DMA setup installed SID
`0x1801` in slot 6 on CB74 before Wi-Fi started. The Wi-Fi allowlist contains
only CB74, so its planner correctly failed closed on that active route.

0389 keeps the 0388 linked kernel, RAMDisk, Wi-Fi profile, GPU/touch settings,
and all other boot arguments. It changes only `marble-audio=3` to
`marble-audio=1` and refreshes the boot identity. In the exact integrated
source used by 0388, `marble-audio=1` remains nonzero (so the legacy APM/amp/
tone path is skipped), but `native_marble_audio_dma_prepare()` returns before
allocating or programming an audio SMMU route because it requires a value of
at least 2. Audio is intentionally unavailable for this Wi-Fi-only round.

| Item | Frozen value |
|---|---|
| Production source | `interrupt` / `e630104`; no kernel-source change |
| 0388 integrated XNU patch SHA-256 | `024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3` |
| Image | `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0389-20261219/shim/shim-xnu.img` |
| Image size / SHA-256 | 122,892,288 bytes / `9e80e19fcba9edf3b003e416384637c718745390716a470611e719552a8a0f3e` |
| Patched kernel SHA-256 | `3c134ac5bf49b6ff567cc055e0c338bb31518fc8f4d2c54fe193b4fd8f5eb6c0` |
| RAMDisk SHA-256 | `f139566c8d27500d2d26148d27a62fb4694494ccd514b9709c7c0119d165ff66` |
| `marbletime` | `1797690084` |
| Boot line | 588 bytes; maximum 590 |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |
| Budget before launch | Wi-Fi 88/120; GPU 246/300 |
| Budget after one authorized launch | Wi-Fi 89/120; GPU 247/300 |

The complete command line is the 0388 frozen command line with only
`marble-audio=3` changed to `marble-audio=1` and
`marbletime=1797668190` changed to `marbletime=1797690084`.

## Device and persistent-write boundary

- Only `fastboot boot` is authorized. No `flash`, `erase`, `format`,
  `set_active`, GPT, `persist`, `modemst`, or other storage operation.
- Before launch, the device must be Recovery on serial `2aa26095`; recheck
  product `marble`, userdata geometry start `24858624` / size `470183896`
  sectors, HFSX `HX`, 4096-byte allocation blocks, 4,194,304 total blocks,
  positive free blocks, and pre-ring `SWEETLOG` total/sequence.
- Verify the exact image size/hash and `marbletime=1797690084` immediately
  before launch. The post-ring identity must match and the captured ring must
  contain this boot's audio-skip and Wi-Fi runtime witnesses.
- Record the pre-ring and post-ring `SWEETLOG` counters, but do not require
  cross-boot monotonic growth. The exact logger source used for this kernel
  (`out/wifi-repair-0387/marble-unified-20261219.complete.patch`, SHA-256
  `024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3`)
  defines `marble_log_total` in zero-initialized BSS and initializes the
  flusher's `flushed` and `seq` to zero on each kernel boot. A new post-ring
  may therefore have lower counters than the pre-ring; identity plus
  current-run markers are the freshness test.
- Do not change the CB74 allowlist, force a route, overwrite an occupied
  SMR/S2CR, or enable BME outside the existing Wi-Fi runtime's successful
  SMMU path.
- Do not test audio. If `en0` becomes operational, the operator may toggle
  Wi-Fi and observe interface/scan status only. Do not associate or share
  credentials in chat.

## Expected diagnostic witnesses and decision rules

- `MarbleAudio: DMA prepare failed stage 0 (need marble-audio=2 or 3)` is the
  positive witness that value 1 skipped audio DMA setup. A
  `MarbleAudio: DMA stream=1801 ... bank=74` line means the isolation failed;
  record it and do not infer that CB74 was free.
- PCI Command must remain safe:
  `before=after=0x100002 action=0 errno=0`.
- The Wi-Fi planner must no longer reject CB74 because of the 0388
  MarbleAudio slot-6 route. Preserve any new SMMU conflict values; do not
  change route policy or try a different bank.
- A configured SMMU route is not itself a Wi-Fi pass. Require the existing
  BME guard, firmware/MHI witnesses, `en0` control readiness, and operator
  scan observation. No association/DHCP/connectivity claim unless separately
  authorized and frozen.
- If any preflight gate fails, do not launch. If the device hard-hangs, stop
  and advise holding the power button. Do not retry 0389.

## One-shot launch command

After this criteria commit, successful immediate preflight, and the user's
authorization already given for the next single Wi-Fi boot:

```bash
SERIAL=2aa26095 bash scripts/boot_interactive.sh \
  /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0389-20261219/shim/shim-xnu.img
```
