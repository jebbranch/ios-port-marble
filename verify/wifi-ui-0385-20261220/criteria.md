# Wi-Fi UI user-client contract · 0385 one-shot criteria

Date: 2026-12-20. Branch: `interrupt`.

## Candidate and scope

0389 passed the kernel/network path but left the status-bar icon hollow:
`en0 caps=0` and four type-0 `IO80211Interface::newUserClient()` refusals.
0385 adds the smallest UI-facing IOKit open contract: a kernel
`IO80211APIUserClient` with `initWithTask` → `attach` → `start`, bounded
`clientClose`/`clientDied` and selector logging, and a type-0-only open path.
Every external selector still returns `kIOReturnUnsupported`; this round
measures whether the open contract is accepted and what the client asks for.
It does not claim to implement the full Apple Wi-Fi user-client ABI.

This round deliberately does not change `en0` capabilities (`caps=0` remains
unchanged), Apple80211 ioctl answers, link events, SMMU routing, BME, MHI,
WPA2, DHCP, ARP, audio, or GPU behavior. The frozen 0389 profile is retained
with `marble-audio=1` so MarbleAudio does not occupy CB74.

| Item | Frozen value |
|---|---|
| Integrated XNU baseline | 0388 / `e630104` source; complete patch SHA-256 `024aef33b9041a6465edea43a4e48c88d1c42d924d8684e30892a410e47b86c3` |
| New patch | `xnu/patches/0385-marble-wifi-api-userclient.patch` |
| Candidate image | `out/wifi-ui-0385-20261220/shim-xnu.img` |
| Image size / SHA-256 | 122,896,384 bytes / `66a1c5afd124bd2db73c47292f581c1fad85f1f9df39869d07ee57a348e8b81c` |
| Raw kernel SHA-256 | `1a81e583ec30999461c4b41f2b847cad9524c91fd0fab6062dbfa5c429b226fc` |
| CNTP-patched kernel SHA-256 | `733ac96926e9430c38f45aead19bd095cca3e04ed034ef43e8f0754922a39115` |
| CNTP NOP offset | `0x584388`, exactly one raw `msr CNTP_CTL_EL0, x8` |
| `marbletime` | `1797698666` |
| Boot line | 588 bytes; maximum 590 |
| RAMDisk | 39 entries / 91,997,932 bytes |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |
| Budget before launch | Wi-Fi 89/120; GPU 247/300 |
| Budget after one launch | Wi-Fi 90/120; GPU 248/300 |

The complete boot line is frozen exactly as follows:

```text
debug=0xc serial=3 cpus=8 keepsyms=1 -noprogress rd=ufsroot0 ufsroot=userdata ufsroot_lba=0x3603600 ufsroot_blocks=5243387 ufsrw=1 rootrw=1 wdt=-1 marbleusb=2 marblesample=- cs_enforcement_disable=1 unentitled_ios_sim_launch=1 marbleiolog=- marbleadsp=1 gicrstride=0x40000 marblecfg=m1 marbleglink=1 marblei2c=1 marblebufs=30 marbleprelink=1 marblegpu=2 marblegpudelay=20000 marblemetal=1 marblefb_hz=30 marble-audio=1 marbleaudioinstall=1 marblewifi=3 marblewififw=3 marblewifimhi=30 marblewifidrv=4 marblewifinet=1 marblewifitouch=1 sweetwpa=1 marbleadspdelay=3000 marbletime=1797698666
```

## Device boundary and immediate preflight

- Exactly one RAM-only `fastboot boot` is in scope, for serial `2aa26095`.
- No `flash`, `erase`, `format`, `set_active`, GPT, `persist`, `modemst`,
  or other storage operation.
- Do not test audio or actively collapse the GPU. Do not share the Wi-Fi
  password in chat; use the already-saved network if the UI requires joining.
- Immediately before launch, require Recovery, product `marble`, unchanged
  userdata geometry (start `24858624`, size `470183896` sectors), HFSX `HX`,
  4096-byte allocation blocks, 4,194,304 total volume blocks, positive free
  space, and a fresh pre-ring record.
- Recheck the exact image size/hash above, verify `marbletime=1797698666`,
  unique marker count, CNTP NOP, and the frozen 588-byte boot line. If any
  gate fails, stop and refreeze rather than boot.
- A post-run ring is admissible only if its identity matches
  `marbletime=1797698666`; SWEETLOG totals are boot-local and are recorded,
  not compared for cross-boot growth.
- If the device is not in Recovery or cannot be read on the required serial,
  do not launch. If it hard-hangs, stop and advise holding the power button;
  do not retry 0385.

## Operator observation and decision rules

For the first observation after SpringBoard is ready, open Settings → Wi-Fi
and note the status-bar icon (hollow or filled), the displayed network state,
and whether the saved network remains associated. Avoid toggling Wi-Fi or
switching networks before that first observation. Report any apparent
disconnect with its approximate time; do not provide credentials.

The 0385 ring should show `MARBLE WIFI UC0385: open type=0 client=...` when
`newUserClient()` returns success. It logs at most 64 external selector calls
and at most 16 close/death events; selector input is not dumped. Since
`IOServiceOpen` performs sandbox checks after `newUserClient()` returns, this
marker proves the kernel created/started the client, not by itself that
userspace received a working connection.

Because selectors deliberately remain unsupported, a hollow icon is still a
valid diagnostic outcome. Record the observed selector numbers and return
status rather than adding methods or changing capability bits during this
round. The 0389 `leave` followed by a successful rejoin/DHCP/ARP sequence was
an explicit `wifid` cleanup, not evidence of involuntary radio loss.

## Existing evidence and artifact record

0389 already passed SMMU/BME/MHI/firmware, five scans, WPA2 association, DHCP,
and bidirectional ARP. The candidate static audit verifies the new user-client
symbol and unique marker, all 10 kernel segments, the 11th RAMDisk segment,
ADT RAMDisk mapping, CNTP NOP, and boot-line budget. The only MARBLEFW1 entry
that differs from 0388 is `prelink.rel`, rebuilt for the changed kernel.

See [build record](build.md) and [static preflight](static-preflight.json).
No device launch has occurred for 0385.
