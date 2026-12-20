# Battery poll timing witness · 0393 one-shot criteria

Date: 2026-12-20.

## Candidate and scope

0393 is a diagnostic-only follow-up to 0392. It leaves the battery mapping,
framebuffer/GPU, and Wi-Fi code unchanged. It adds one `MARBLE BATT TIME2`
record per successful battmgr poll:

- `t_us`: monotonic poll-start time in microseconds;
- `gap_us`: time since the preceding poll actually started;
- `poll_us`: total time through `MarbleBattery::publish()`;
- `update_us`: duration spent inside `IOPMPowerSource::updateStatus()`;
- the sampled USB/status and published external/charging flags.

The timing witness is intended to separate three possibilities observed in
0392: a delayed battery timer, slow property/client notification work, or a UI
frame stall that happens independently. It does not change the battery source
or claim to fix the UI stall. The black scanout tearing also remains unresolved:
the staged framebuffer still copies into one active scanout buffer.

No Wi-Fi route/DMA gate or GPU power policy is changed. No device partition
write is permitted.

| Item | Frozen value |
|---|---|
| Source commit | `4b563d9` |
| Image | `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0393-20261220/shim-xnu.img` |
| Image size / SHA-256 | 122,912,768 bytes / `ebea3352289f34d044b47569c09c89a21899327c5aaa725412e2b2190c17a5b0` |
| Raw linked kernel SHA-256 | `fbb685ca173a42ba3a0fff8b00f6a5afebf0a41dca1b192ed070033635880964` |
| CNTP-NOP kernel SHA-256 | `62f68b5a5ec5187c66e885a571617f1579857d49274d1ced6004277659ee6c56` |
| CNTP NOP offset | `0x588388` (one raw occurrence) |
| `marbletime` | `1797753997` |
| Boot line | 588 bytes; maximum 590 |
| RAMDisk | 39 entries / 91,997,932 bytes |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |

## Static and device preflight

The exact image passed `static-preflight.json`: all ten kernel segments, the
shim/payload/image relationships, 39-entry `MARBLEFW1` RAMDisk, ADT map,
unique CNTP NOP, and required framebuffer/HID/Wi-Fi/battery markers were
verified. `MARBLE BATT TIME2` occurs once in the kernel and once in the image.
Only `prelink.rel` differs from the 0390 RAMDisk baseline.

Immediately before launch, `preflight-launch.json` must pass read-only checks
for serial `2aa26095`, product `marble`, userdata geometry
`24858624 / 470183896` sectors, HFSX `HX`, 4096-byte allocation blocks, and
4,194,304 total blocks. No device writes are allowed.

## One-shot execution

The user authorized direct launch once the candidate is ready. Perform exactly
one RAM-only handoff:

```bash
SERIAL=2aa26095 bash scripts/boot_interactive.sh \
  /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0393-20261220/shim-xnu.img
```

No `flash`, `erase`, `format`, slot, GPT, `persist`, or `modemst` operation is
allowed. Do not retry this image if handoff fails or the phone hangs.

## Operator test and interpretation

1. Keep the same screen/test workload open and note responsiveness before
   connecting power.
2. Connect power, note when the status indicator changes and whether app/touch
   response pauses; leave it connected briefly.
3. Disconnect power and observe the same things for at least two battery
   polling intervals. Report any response pause before/after each transition.
4. Return to Recovery after testing so the identity-matched ring can be read.

The ring must contain `marbletime=1797753997` and `MARBLE BATT TIME2` records
for both connected (`usb=1 status=1`) and disconnected (`usb=0 status=2`)
states. Compare `gap_us` around the operator-observed pause with the nominal
3,000,000-us poll interval, compare `update_us` to surrounding samples, and
align those records with `FB RATE1` / `UI LIVE1` gaps. These are diagnostic
measurements only; without a matched latency increase, do not blame
`updateStatus()` for sluggishness. This round does not attempt to clear black
tearing or validate the visible charge icon.

Launching this candidate consumes the next combined slot: Wi-Fi **95/120**,
GPU **253/300**.
