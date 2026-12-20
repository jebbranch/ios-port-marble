# Battery GLINK mapping + witness · 0392 one-shot criteria

Date: 2026-12-20.

## Candidate and scope

0392 starts from the 0391 battery-state mapping and adds one runtime witness:

- external power comes from the PMIC-Glink battmgr USB-online property, not the
  sign of instantaneous current;
- battmgr `status=1` means charging and `status=4` means full, but only while
  USB-online is asserted;
- battmgr's negative=charging current is negated before it is published to
  `IOPMPowerSource`;
- `MARBLE BATT MAP1` prints the sampled percentage/voltage, raw and published
  current, USB-online value, status, and the exact flags passed to `publish()`.

The USB-online field's unplug behavior is not yet proven. A 0390 sample had
`usb=1`, but did not include a controlled unplug/replug sequence. This boot is
specifically to test that field; if it remains 1 after unplugging, the mapping
is not a pass and must be revisited with connector state. The candidate does
not change framebuffer scanout ownership or add a DPU page flip, so the
previously reported display tearing is still unresolved.

No Wi-Fi route or DMA gate is widened, no GPU collapse is attempted, and no
device partition is written.

| Item | Frozen value |
|---|---|
| Source commits | `fa5c86b` (0391 mapping), `d0abed4` (0392 witness/marker gates) |
| Image | `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0392-20261220/shim-xnu.img` |
| Image size / SHA-256 | 122,912,768 bytes / `24ef4e4a89a6caecd6bab9134de1e7d2af15be40635a79ab263e0c21a0de5ffc` |
| Raw linked kernel SHA-256 | `6a19edea4fce8d816913a772fd79efe7907617cddaf4ee9482df2ec2822a4088` |
| CNTP-NOP kernel SHA-256 | `8a7b4293054da979c2e28bd76dcfb43dd0cb3fce3d7f661de0c2d61815ea65a1` |
| CNTP NOP offset | `0x588388` (one raw occurrence) |
| `marbletime` | `1797750729` |
| Boot line | 588 bytes; maximum 590 |
| RAMDisk | 39 entries / 91,997,932 bytes |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |

## Static and device preflight

`static-preflight.json` passed against this exact image. It confirms all ten
kernel segments, the shim/payload/image byte relationships, the 39-entry
`MARBLEFW1` RAMDisk, the unique CNTP NOP, and the existing Wi-Fi/UI/framebuffer
markers plus the unique battery witness. Only `prelink.rel` differs from the
0390 RAMDisk baseline.

The read-only Recovery preflight is in `preflight-launch.json`. It requires
serial `2aa26095`, product `marble`, userdata geometry `24858624 / 470183896`
sectors, HFSX `HX`, 4096-byte allocation blocks, and 4,194,304 total blocks.
No device write is permitted.

## One-shot execution

The user authorized a direct launch after the candidate is ready. Perform
exactly one RAM-only handoff:

```bash
SERIAL=2aa26095 bash scripts/boot_interactive.sh \
  /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0392-20261220/shim-xnu.img
```

No `flash`, `erase`, `format`, slot, GPT, `persist`, or `modemst` operation is
allowed. Do not retry this image if handoff fails or the device hangs.

## Operator test and pass rule

1. With the cable disconnected, note the battery percentage and whether the
   charging indicator is absent.
2. Connect power and check that the indicator appears; after a few minutes,
   note whether the percentage moves.
3. Disconnect power and allow at least one 3-second battery poll. The charging
   indicator should clear. If it stays on, report that explicitly.
4. After testing, reboot to Recovery so the identity-matched ring can be read.

The ring must contain `marbletime=1797750729` and at least one
`MARBLE BATT MAP1` sample. During charging, the expected witness is
`usb=1 status=1 raw_ma<0 ma>0 ext=1 charging=1`; after unplug, it must report
`usb=0 ext=0 charging=0`. UI behavior and the witness must agree. A static
fallback alone is a failure.

Wi-Fi, touch, and display are not new pass claims in this round. Launching this
candidate consumes the next combined budget slot: Wi-Fi 94/120 and GPU 252/300.
