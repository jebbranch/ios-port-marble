# Wi-Fi UI + staged framebuffer + PMIC battery · 0390 one-shot criteria

Date: 2026-12-20.

## Candidate and scope

0390 is based on the tested 0387 touch-normalization candidate. It adds:

- `0388-marble-fb-staged-scale.patch`: compose scaled frames in a kernel
  staging buffer, replace per-pixel division with an incremental nearest-neighbor
  mapper, then publish one contiguous copy to scanout memory;
- `0389-marble-battery-enable-pmic-glink.patch`: make the m1 profile enable the
  already-implemented read-only PMIC-Glink battmgr client. The host profile
  composer is updated to the same m1 literal.

No Wi-Fi route is widened, no PCI/SMMU safety gate is bypassed, and no GPU
collapse is attempted.

| Item | Frozen value |
|---|---|
| Local source commit | `5e7d83d` plus profile alignment commit `eae81c6` |
| Image | `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0390b-20261220/shim-xnu.img` |
| Image size / SHA-256 | 122,896,384 bytes / `bed3c3870e1465c053cc0907119c6e59262a57d7ad3c29d7cf43a839e3965349` |
| Raw linked kernel SHA-256 | `e874d8bac9a01a3649a80ee51b5345581f8ee8c7211c4b3b828f376334936998` |
| CNTP-patched kernel SHA-256 | `721058c73cb09d5093b63eec275461d071136d1e3b04d6c1dad6cdd7d476a934` |
| CNTP NOP offset | `0x584388` (one raw occurrence) |
| `marbletime` | `1797745642` |
| Boot line | 588 bytes; maximum 590 |
| RAMDisk | 39 entries / 91,997,932 bytes |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |

## Read-only device preflight

`preflight-launch.json` passed immediately before launch on serial
`2aa26095`: product `marble`, Recovery, unchanged userdata geometry,
HFSX `HX` / 4096-byte blocks / 4,194,304 total blocks, free blocks
`367473`, pre-ring `total=821734 / seq=1505`, and no device writes.

## Static validation

`static-preflight.json` passed against the exact image. It verifies the
Android boot v4 body, all ten kernel segments, the exact MARBLEFW1 RAMDisk,
ADT RAMDisk mapping, the unique CNTP NOP, 588-byte boot line, Wi-Fi symbols,
and the unique markers:

```text
MARBLE FB FIT: logical=1125x2436 panel=1080x2400 mode=scale
MARBLE HID FIT: normalized panel=1080x2400 logical=1125x2436
MARBLE FB STAGE: enabled=%u bytes=%u
```

## One-shot execution

Exactly one RAM-only handoff is authorized:

```bash
SERIAL=2aa26095 bash scripts/boot_interactive.sh \
  /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0390b-20261220/shim-xnu.img
```

No `flash`, `erase`, `format`, slot, GPT, `persist`, or `modemst` operation is
allowed. Do not retry this image if the handoff fails or the device hangs.

## Post-boot observations and ring decision

Before changing Wi-Fi settings, test center and edge taps, keyboard side
buttons, and app-switch gestures. Note visible black bands or tearing and
whether the staged path makes the artifact less persistent.

The post-run ring is admissible only if it contains
`marbletime=1797745642` and its counters advance from the preflight snapshot.
The framebuffer witness must include `FB STAGE enabled=1`, `FB FIT`, and
`HID FIT`. Compare `FB SYNC1` copy times and `B=10368000` with 0387; do not
infer physical vblank from a timer marker.

Battery is a pass only if the ring shows the PMIC-Glink probe/response path
(`SWEET BATT`) and a non-static `MARBLE BATTERY` sample reaches the
`IOPMPowerSource`; a lone static fallback is a failure. Wi-Fi remains
independent: interface-up, scan, association, DHCP and connectivity must be
reported from explicit evidence, not from staging.
