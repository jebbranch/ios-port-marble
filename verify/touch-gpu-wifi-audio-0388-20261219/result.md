# 0388 one-shot launch and diagnostic result

Date: 2026-12-19. Branch: `interrupt`.

## Launch and preflight

- Frozen criteria: [`criteria.md`](criteria.md), committed in `2b53c28`.
- Immediate read-only Recovery preflight:
  [`preflight-launch.json`](preflight-launch.json), committed in `387387e`.
- The device was initially in Android. To meet the frozen Recovery-only
  preflight requirement, it was returned to Recovery with `adb reboot recovery`;
  the preflight itself made no device writes.
- Preflight passed: product `marble`, state `recovery`, userdata start/size
  `24858624 / 470183896` sectors, HFSX `HX`, 4096-byte allocation blocks,
  4,194,304 total blocks, 386,152 free blocks. Pre-ring was
  `total=1161376`, `seq=5994`.
- Image:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0388-20261219/touch-gpu-wifi-audio-0388-20261219.img`
- Image size / SHA-256: 122,892,288 bytes /
  `a3278af6731fd108c4503bfd6635a9ac9fb1bcae2f34f834eefe22a74b063c65`.
  `marbletime=1797668190` occurred once; `marblereboot=1` was absent.
- Exactly one `scripts/boot_interactive.sh` invocation was made after the
  explicit user authorization. It transitioned Recovery to bootloader and
  issued only RAM-only `fastboot boot`: Sending and Booting both returned
  `OKAY`; the image was handed over as a KEEPALIVE boot. No flash, erase,
  format, slot, partition, or modem-storage operation was issued.
- The operator later reported the device rebooted. ADB confirmed Recovery and
  product `marble` before the ring was read.

## Ring identity and counter criterion

The new capture is kept locally (device logs are not committed):

- Decoded ring: `logs/ring-wifi-0388-20261219.txt`,
  SHA-256 `e0302658e00f61c45a322dd2327e13a017b4d8c541c5201c9a442af252cf7c8f`.
- Raw ring: `logs/raw/ring-wifi-0388-20261219.bin`,
  SHA-256 `8acecf10dd28307f57f717cfa129e21adfb806a4642ccf44ec9f6e750c3b292e`.
- Header: `SWEETLOG` v1, capacity 4 MiB, `total=278275`, `seq=271`.
- The ring contains `marbletime=1797668190`, matching the 0388 image, and the
  0388 Wi-Fi runtime and conflict marker.
- **Frozen counter-advance criterion did not pass:** post-ring total/sequence
  (`278275 / 271`) are lower than the pre-ring values (`1161376 / 5994`).
  A later audit of the exact integrated XNU patch used by 0388
  (`024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3`)
  explains this: `marble_log_total` is static BSS, and the flush thread's
  `flushed` and `seq` are initialized to zero on every kernel boot. These
  counters are per-boot, not monotonic across boots. The cross-boot increment
  check in the frozen 0388 criteria was therefore overstrict; the unique
  matching identity and current Wi-Fi markers make this ring the 0388
  diagnostic record. Do not retry 0388.

## Wi-Fi result

- `wpa_supplicant v2.12` initialized and tried to open `en0`; the station
  control endpoint was not ready on its first recorded attempt
  (`errno=2`, `ENOENT`). No interface-up, scan, association, DHCP, or
  connectivity evidence was recorded.
- Both PCI Command checks were safe and stable:
  `before=0x100002 after=0x100002 action=0 errno=0`.
- MSI capability passed with `msi-cap a=0x50 b=0x5`. The runtime mapped the
  PCI/SMMU windows and prepared its DMA arena, then the SMMU snapshot rejected
  the candidate with `smmu-rejected a=0x10 b=0x1` (`EBUSY`, step 1).
- The new read-only conflict witness is:

  ```text
  MARBLE WIFI SMMU CONFLICT: slot=6 reason=2 sid=0x1c01 bank=74 smr=0x80001801 s2cr=0x4a
  ```

  Per the frozen reason map, `reason=2` means candidate-bank overlap. The
  conflict is in slot 6 while the planner considers CB74; the raw SMR/S2CR
  values are preserved above.
- The same identity-matched ring records `MarbleAudio: DMA stream=1801
  IOVA=30000000 ... bank=74` at line 1316 and `DSP audio framework ready` at
  line 1325, before the Wi-Fi conflict at line 1449. The exact integrated XNU
  patch used for this build (SHA-256
  `024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3`)
  shows `native_marble_audio_dma_prepare()` selecting the highest eligible
  unused bank, then programming `SMR` for SID `0x1801` and `S2CR` for that
  bank. With `marble-audio=3`, this path ran first and selected CB74 / slot 6.
  The conflict is therefore attributable to this boot's MarbleAudio DMA
  context, not an unidentified pre-existing route. It still does not authorize
  changing or sharing that route.
- The runtime exited with `errno=16 milestone=5`. No context-bank check, route
  installation, BME enable, firmware/MHI-ready witness, or evidence that
  `en0` became operational followed. Wi-Fi remains unavailable; 0388 was
  diagnostic, not a functional fix.

## Other observations and decision

The ring contains SpringBoard/UI and GPU activity plus userspace crash records
for `dasd`, `SiriTTSSynthesiz`, `KonaSynthesizer`, and `MacinTalkAUSP`. It does
not record the 0387 `shared_region_pager_data_return` panic signature; this
does not establish or refute a causal relationship with Wi-Fi.

0388 is consumed and must not be retried. Hardware budgets are now Wi-Fi
**88/120** and GPU **246/300**. Keep the route fail-closed; next investigate
the interaction between the independently allocated MarbleAudio CB74 and the
Wi-Fi CB74 allowlist. For future boots, record the pre-ring counters but use
the unique image identity and current-run witnesses—not cross-boot counter
growth—to validate the ring.
