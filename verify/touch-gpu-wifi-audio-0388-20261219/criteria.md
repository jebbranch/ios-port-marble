# Wi-Fi SMMU conflict snapshot · 0388 one-shot criteria

Date: 2026-12-19.

## Candidate and scope

0388 carries the 0387 touch/GPU/Metal/Wi-Fi/audio profile with one diagnostic
addition: if route planning rejects a conflicting SMMU stream mapping, the
ring reports its slot, reason bits, SID/candidate bank, and raw SMR/S2CR pair.
This does **not** select another bank, accept the route, alter context writes,
or relax the BME guard. The image has not been booted; a fresh explicit
one-shot authorization is required.

| Item | Frozen value |
|---|---|
| Branch / production source | `interrupt` / `e630104` |
| Follow-up host-test fixture commit | `4cece08` (test-only; not part of the kernel image) |
| Image | `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0388-20261219/touch-gpu-wifi-audio-0388-20261219.img` |
| Image size / SHA-256 | 122,892,288 bytes / `a3278af6731fd108c4503bfd6635a9ac9fb1bcae2f34f834eefe22a74b063c65` |
| Raw linked kernel SHA-256 | `375c45d6b2702c9c23b3eafbf4de9ed1e360a2e88b172a075cff95c71d10eaa0` |
| CNTP-patched kernel SHA-256 | `3c134ac5bf49b6ff567cc055e0c338bb31518fc8f4d2c54fe193b4fd8f5eb6c0` |
| CNTP NOP offset | `0x584388` (exactly one raw instruction; replaced by `1f2003d5`) |
| `marbletime` | `1797668190` |
| Boot line | 588 bytes; maximum 590 |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |
| RAMDisk | 39 entries, 91,997,932 bytes |
| Shared budget before launch | Wi-Fi 87/120; GPU 245/300 |
| Budget after one authorized launch | Wi-Fi 88/120; GPU 246/300 |

The exact command line embedded in the payload is:

```text
debug=0xc serial=3 cpus=8 keepsyms=1 -noprogress rd=ufsroot0 ufsroot=userdata ufsroot_lba=0x3603600 ufsroot_blocks=5243387 ufsrw=1 rootrw=1 wdt=-1 marbleusb=2 marblesample=- cs_enforcement_disable=1 unentitled_ios_sim_launch=1 marbleiolog=- marbleadsp=1 gicrstride=0x40000 marblecfg=m1 marbleglink=1 marblei2c=1 marblebufs=30 marbleprelink=1 marblegpu=2 marblegpudelay=20000 marblemetal=1 marblefb_hz=30 marble-audio=3 marbleaudioinstall=1 marblewifi=3 marblewififw=3 marblewifimhi=30 marblewifidrv=4 marblewifinet=1 marblewifitouch=1 sweetwpa=1 marbleadspdelay=3000 marbletime=1797668190
```

## Persistent-write and device boundary

- The only bootloader operation is `fastboot boot`; no flash, erase, format,
  active-slot, GPT, `persist`, or `modemst` operation.
- `marbleaudioinstall=1` and `sweetwpa=1` retain the prior profile's bounded
  HFSX staging behavior. The boot image itself remains RAM-only.
- Do not test or modify the baseband. Do not actively collapse the GPU.
- No Wi-Fi password should be shared in chat.
- The source tree and this criteria must remain unchanged after the one-shot
  authorization; if any binary or hash differs, stop and refreeze.

## Preflight immediately before a launch

Run the existing read-only preflight for serial `2aa26095`. Require product
`marble`, Recovery state, unchanged partition geometry (start sector
`24858624`, size `470183896`), HFSX signature `HX`, 4096-byte allocation
blocks, 4,194,304 volume blocks, and positive free space. Record the pre-ring
SWEETLOG total/sequence. Verify the exact image size and SHA-256 above and
confirm its `marbletime` is `1797668190`. The post-launch ring is valid only
when that identity matches and its counters advance from this preflight.

If any gate fails, do not start the image; refresh the preflight and freeze a
new criteria file first.

## One-shot execution and decision rules

After the criteria commit, live preflight, and a fresh explicit user
authorization, run exactly once:

```bash
SERIAL=2aa26095 bash scripts/boot_interactive.sh \
  /Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0388-20261219/touch-gpu-wifi-audio-0388-20261219.img
```

Primary witness: the PCI Command marker must still show memory decode enabled
and bus mastering disabled (`before=after=0x100002 action=0 errno=0`, unless a
documented safe MEM-only recovery is recorded). Then inspect the new SMMU
marker:

```text
MARBLE WIFI SMMU CONFLICT: slot=%u reason=%u sid=%#x bank=%u smr=%#x s2cr=%#x
```

- `reason=1`: SID overlap; `reason=2`: candidate-bank overlap; `reason=3`:
  both. Preserve the exact slot and raw register values.
- An SMMU snapshot rejection should remain fail-closed before context check,
  route installation, BME enable, firmware/MHI readiness, or `en0` creation.
- If the marker is absent, the image does not provide the needed evidence.
  Record that result; do not infer that the route is free.
- Do not force a route, change CB74, write an existing SMR/S2CR, or continue
  network tests after an unexpected SMMU transition. A register value alone
  does not identify its owner.
- WPA `en0` `ENOENT` is downstream if the kernel control endpoint is absent;
  it is not evidence that the daemon failed to start.
- If `en0` does come up, limit interaction to observing interface/scan status;
  do not associate or expose credentials on this diagnostic round.
- Return the phone to Recovery before collecting the ring. If it hard-hangs,
  stop and advise holding the power button. Do not retry this candidate.

The 0387 `shared_region_pager_data_return` panic remains a separate unresolved
issue; this Wi-Fi diagnostic cannot establish or refute a causal link.
