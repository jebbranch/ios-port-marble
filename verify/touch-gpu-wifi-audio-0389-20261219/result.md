# 0389 one-shot launch result

Date: 2026-12-19. Branch: `interrupt`.

## Preflight and launch

- Frozen criteria: [`criteria.md`](criteria.md), latest pre-launch correction
  committed as `3f813ad`.
- Immediate read-only Recovery preflight:
  [`preflight-launch.json`](preflight-launch.json), committed as `936f091`.
- Preflight passed: product `marble`, Recovery state, userdata start/size
  `24858624 / 470183896` sectors, HFSX `HX`, 4096-byte blocks,
  4,194,304 total blocks, 393,887 free blocks. Pre-ring was
  `total=278275`, `seq=271`. SWEETLOG counters are boot-local and are
  recorded, not compared for cross-boot growth.
- Image:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-repair-0389-20261219/shim/shim-xnu.img`
- Image size / SHA-256: 122,892,288 bytes /
  `9e80e19fcba9edf3b003e416384637c718745390716a470611e719552a8a0f3e`.
  `marbletime=1797690084` occurred once; `marble-audio=1` occurred once;
  `marble-audio=3` and `marblereboot=1` were absent.
- Exactly one RAM-only `fastboot boot` invocation was made under the user's
  authorization. Sending and Booting both returned `OKAY`; no flash, erase,
  format, partition, GPT, or modem-storage operation was issued.

## Ring identity

- SWEETLOG v1: `total=322441`, `seq=259`.
- Raw ring SHA-256:
  `89abac6f14b0ef3ac969d06e5d30f14812a62d757a5a75b5a9d0958d1abf455b`.
- Decoded ring SHA-256:
  `1b4af54dbb37b563bdfabc440540b94972175c426e24e259c18f6dd87ba789e1`.
- The ring contains the exact 0389 identity `marbletime=1797690084`.

## What passed

The 0389 isolation change removed the 0388 CB74 collision:

- `MarbleAudio: DMA prepare failed stage 0 (need marble-audio=2 or 3)` confirms
  that `marble-audio=1` skipped the audio DMA/SMMU route.
- There is no 0389 `MARBLE WIFI SMMU CONFLICT` marker.
- PCI Command remained safe (`before=after=0x100002 action=0 errno=0`).
- Wi-Fi SMMU progressed through steps 1, 2, 3, 5, 6 and 7 on CB74 / slot 6;
  MSI polling, BME enable, control endpoint registration, MHI, BHI transfer,
  MSI observation and `firmware-and-stack-ready` all appeared.
- `en0` came up with MAC `00:03:7f:12:31:83`; the driver started a scan and
  completed five scan sessions. The ring reports nearby APs, including
  `CMCC-EDU` at channel 6.
- `wifid` then issued a real WPA2 join:
  `join: layout=592 ssid_len=8 bssid=0 key_len=32 cipher=6`.
  The kernel reported `join finished: result=0`, association result `1`, and
  state reads reached `4` (`MARBLE_NW_STA_UP`).
- DHCP ACK and ARP traffic followed:
  `yiaddr 192.168.144.72`, DNS `192.168.144.25`, `configd en0 add address
  192.168.144.72`, and repeated bidirectional ARP replies.
- There is no `net-if-down`, `link lost`, `smmu-rejected`, or Wi-Fi runtime
  failure in this ring.

This is a **kernel/network-level Wi-Fi pass** for the current scope: radio,
firmware/MHI, SMMU/DMA, association, DHCP and ARP all worked in one run.

## Why the status-bar icon stayed hollow

The ring also shows the remaining UI integration gap:

- `en0 is up ... caps=0`; the network interface is published without enabled
  interface capabilities.
- Four attempts to open the interface's type-0 IOKit user client were refused:
  `IO80211Interface uc type 0 refused (ioctl path)`.
- The current `0304-marble-wifi-net-interface.patch` intentionally returns
  `kIOReturnUnsupported` from `IO80211Interface::newUserClient()` and relies
  on the BSD ioctl path instead.
- The real iPhone X registry has an `IO80211APIUserClient` attached to the
  Wi-Fi interface; its sandbox explicitly permits the
  `IO80211APIUserClient` / `IOUserUserClient` class. Our legacy shim does not
  currently provide that UI-facing user-client contract.

Therefore the operator's hollow icon is consistent with a missing
IO80211/UI contract, not with a failed radio join. The operator's “it connected
then disconnected” likely includes the explicit `wifid` cleanup sequence:
the ring logs `leave` / `explicit link down`, immediately followed by a new
join that succeeds. Later DHCP and ARP activity continues; no involuntary link
loss is recorded.

## Decision and next offline work

0389 is consumed and must not be retried. Budgets after this launch are Wi-Fi
**89/120** and GPU **247/300**.

The next candidate should stay offline until a safe, minimal UI-facing change
is prepared and statically checked. The current evidence points to two
separate, testable changes:

1. Add a bounded `IO80211APIUserClient`/type-0 open path (at minimum a
   lifecycle-safe user client that does not alter the already-working ioctl
   and network paths).
2. Advertise the appropriate `en0` interface capabilities instead of
   `caps=0`, then observe whether Settings/status bar begins to consume the
   existing state/link events.

Do not change SMMU routing, BME policy, WPA credentials, or the now-working
association/DHCP path while testing the UI contract.
