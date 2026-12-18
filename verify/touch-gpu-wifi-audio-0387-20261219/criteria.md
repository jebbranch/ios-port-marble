# Touch IRQ + GPU/Metal + Wi-Fi + audio · 0387 one-shot criteria

Date: 2026-12-19.

## Frozen candidate and scope

One interactive RAM-only boot, followed by one short operator test. This
candidate is the 0386 touch/GPU/Metal/Wi-Fi/audio combination with the
PCI-Command safety witness/recovery and bounded WPA control-endpoint retry.
Baseband remains out of scope. The current 0387 image has not been booted.

| Item | Frozen value |
|---|---|
| Branch / source commit | `touch/foxlinne-interrupt` / `08d79b0` |
| Image | `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0387-20261219/touch-gpu-wifi-audio-0387-20261219.img` |
| Image size / SHA-256 | 122,892,288 bytes / `5508b2685defa0b60e93bc9dcd0235f109f138d1f3366702dd2fbe41b0b7304d` |
| Raw linked kernel SHA-256 | `9386e0ada3a096c3c0e43dcb59b9e1fb5598e732f96a045a84f62ca45980af6e` |
| CNTP-patched kernel SHA-256 | `64a67e73d83aee7f17f584fb10968af43debe1aa51263342e9757afc81f2eef9` |
| CNTP NOP offset | `0x584388` (one raw occurrence; replaced with `1f2003d5`) |
| `marbletime` | `1797617160` |
| Boot line | 588 bytes; maximum 590 |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |
| RAMDisk | 39 entries, 91,997,932 bytes |
| Shared budget before launch | Wi-Fi 86/120; GPU 244/300 |

The full boot line embedded in the payload is:

```text
debug=0xc serial=3 cpus=8 keepsyms=1 -noprogress rd=ufsroot0 ufsroot=userdata ufsroot_lba=0x3603600 ufsroot_blocks=5243387 ufsrw=1 rootrw=1 wdt=-1 marbleusb=2 marblesample=- cs_enforcement_disable=1 unentitled_ios_sim_launch=1 marbleiolog=- marbleadsp=1 gicrstride=0x40000 marblecfg=m1 marbleglink=1 marblei2c=1 marblebufs=30 marbleprelink=1 marblegpu=2 marblegpudelay=20000 marblemetal=1 marblefb_hz=30 marble-audio=3 marbleaudioinstall=1 marblewifi=3 marblewififw=3 marblewifimhi=30 marblewifidrv=4 marblewifinet=1 marblewifitouch=1 sweetwpa=1 marbleadspdelay=3000 marbletime=1797617160
```

## Payload and persistent-write boundary

- Kernel, prelink, ADSP/GPU/Wi-Fi firmware and audio HAL are packaged together.
  The prelink is regenerated for the exact raw 0387 kernel.
- `marblegpu=2 marblemetal=1` remain enabled. `METAL_PAYLOAD=0` omits the
  duplicate Metal installer because the volume already has that payload.
- `marbleaudioinstall=1` stages the updated HAL and plist on the HFSX root.
  `sweetwpa=1` stages the signed WPA daemon/job/configuration and may preserve
  the prior loader as `.real` if that backup is absent. These are expected
  filesystem writes from the existing 0386 workflow; the boot image itself is
  still handed to the device only with `fastboot boot`.
- No flash, erase, format, active-slot, GPT, `persist` or `modemst` operation
  is allowed. Baseband is not tested.

## Local validation

The build and static audit are recorded in [`build.md`](build.md) and
[`static-preflight.json`](static-preflight.json). Before this freeze:

- The Wi-Fi archive has 111 wireless objects, with zero missing imports,
  duplicate definitions or XNU collisions. The new PCI guard is present in the
  linked kernel.
- `tools/test_wifi_pci_command_host.py`: 6/6 scenarios PASS.
- `tools/test_wifi_wpa_service_host.py`: 6 checks PASS, including the signed
  station shim and embedded daemon.
- `tools/test_wifi_join_host.py`: 14 scenarios PASS.
- `tools/verify_wifi_xnu_hook.py` against the exact 0387 build tree and bundle:
  PASS.
- Static image audit: Android boot image v4; all 10 kernel segments match the
  CNTP-patched kernel; the 11th payload segment matches the 39-entry RAMDisk;
  ADT RAMDisk mapping matches; both signed Wi-Fi payloads occur exactly once;
  the duplicate Metal installer is absent.

These checks are not a Wi-Fi hardware pass. The PCI guard must report a safe
Command state, SMMU/runtime must progress, and the operator must observe an
actual scan/association/DHCP/connectivity attempt.

## Read-only device preflight

Immediately before launch, run `tools/audio_hang_preflight.py` for `$SERIAL`
and require all of the following:

- Product `marble`, state `recovery`, unchanged partition geometry:
  start sector `24858624`, size `470183896`.
- HFSX signature `HX`, 4096-byte allocation blocks, 4,194,304 total volume
  blocks, and positive free blocks. Free-block count may differ from 0386.
- Record the pre-ring `SWEETLOG` total/sequence. The 0387 ring after the test
  is valid only if its `marbletime` equals `1797617160` and its counters
  advanced from that preflight snapshot.
- The image still has the frozen size and SHA-256 above.

If any item differs, stop and refresh the preflight/criteria before starting.

## One-shot execution and decision rules

After the criteria commit and immediate read-only preflight pass, execute once:

```bash
SERIAL="$SERIAL" bash scripts/boot_interactive.sh \
  /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0387-20261219/touch-gpu-wifi-audio-0387-20261219.img
```

The only bootloader operation is RAM-only `fastboot boot`. Count this as Wi-Fi
**87/120** and GPU **245/300**. Do not retry this image.

1. **Wi-Fi:** inspect the PCI Command marker at the initial guard and each SMMU
   recheck. `action=0` means the command was stable; `action=1` means only MEM
   was restored; `action=2` means BME was already active and the guard refused;
   `action=3/4/5` means read/write/verify failure. A MEM-only restore is
   acceptable only with BME still clear and verified. BME active, failed
   readback, SMMU rejection, or missing control endpoint/en0 is a failure; do
   not infer a pass from staging or a marker.
   The operator tests Wi-Fi on/off, scan, association, WPA handshake, address
   assignment and real connectivity, without sharing the Wi-Fi password.
2. **Touch IRQ:** require the IRQ route/readback and
   `event loop gpio21 interrupt=1`, plus operator confirmation that taps and
   swipes work.
3. **GPU/Metal:** note normal rendering/responsiveness and any artifacts,
   stalls or crashes. Do not actively collapse the GPU.
4. **Audio:** test only a brief sound at system volume no higher than 1/16.
   Record boot-to-first-audible time and loudness; do not play a long tone.
5. If the device hard-hangs, stop and advise holding the power button.

After the operator test, return the phone to Recovery before read-only ring
collection. If the test outcome is incomplete, record it as incomplete rather
than inferring Wi-Fi readiness.
