# Wi-Fi UI user-client contract · 0385 launch result

Date: 2026-12-20. Branch: `interrupt`.

## Launch and ring identity

- The frozen 0385 image was launched exactly once with
  `SERIAL=2aa26095 bash scripts/boot_interactive.sh
  out/wifi-ui-0385-20261220/shim-xnu.img`.
- The script transitioned the phone from Recovery to the bootloader and issued
  one RAM-only `fastboot boot`. Sending and Booting both returned `OKAY`.
  No `flash`, `erase`, `format`, partition, GPT, `persist`, or modem-storage
  operation was issued.
- The phone was later returned to Recovery. The collected ring is
  `logs/raw/ring-wifi-ui-0385-20261220.bin`, SHA-256
  `88fe21d4dc20fffcfb3d9904a2655a82d1d49f78be65138a298f68aa9d3ba646`.
- SWEETLOG v1 reported `total=455069`, `seq=503`. The ring contains the exact
  candidate identity `marbletime=1797698666`; it is admissible for this round.

## 0385 user-client result

The type-0 open contract worked. The ring contains ten successful
`MARBLE WIFI UC0385: open type=0 client=...` records, ten selector records, and
ten bounded `client close` records. There are no 0385 type-refusal records.
Every observed request used selector `0` with `in=0/0` and `out=0/256`.

This is useful, but it is not yet a functional Apple80211 user client:
0385 intentionally returns `kIOReturnUnsupported` from `externalMethod`, and
the interface still reports `caps=0`. The status-bar icon therefore remained
hollow as expected. The next UI candidate must implement the observed selector
ABI and/or advertise the correct interface capabilities; those are separate
changes and should not be conflated with the display fix.

## Wi-Fi behavior

The lower network path remained healthy:

- PCI/SMMU/BME/MHI/BHI and `firmware-and-stack-ready` all appeared;
- `en0` came up, repeated scans completed, and `join finished: result=0`
  appeared;
- DHCP assigned `192.168.144.185`, followed by ARP traffic and
  `configd en0 add address`.

The ring contains two `leave` / `explicit link down` pairs, both in the
`wifid` cleanup/rejoin sequence. It contains no `net-if-down`, `link lost`,
SMMU rejection, or Wi-Fi runtime failure marker. This matches the operator's
observation that the apparent connect-then-disconnect behavior improved: the
remaining explicit leaves are userland state-machine cleanup, not evidence of
an involuntary radio loss.

## Display geometry finding

The ring records:

```text
MARBLE FB: AppleCLCD 1080x2400 stride 4320 ..., presented as 1125x2436
MARBLE SURF: ... 1125x2436 ...
```

The device tree uses display scale `3`, so the presented canvas is
`1125x2436 / 3 = 375x812` points. The browser UA result of `375x812` is
therefore expected; it is the iPhone X logical display profile, not the Redmi
panel's physical resolution.

The current framebuffer implementation then copies that logical surface into
the physical `1080x2400` panel without scaling. It centers the copy using

```text
fOffX = (1125 - 1080) / 2 = 22
fOffY = (2436 - 2400) / 2 = 18
```

and clips the remainder. Because the horizontal difference is odd, the panel
loses 22 pixels on the left and 23 on the right; it loses 18 pixels at both
the top and bottom. At 3x this is roughly 7.3/7.7 points per side and 6 points
vertically. Edge controls such as the keyboard's side buttons are consequently
cropped, while screens with more interior content (for example the multitasking
view) can look normal.

The framebuffer replay test still passes, including its explicit crop
assertion:

```text
python3 tools/test_fb_owner_fence.py
PASS ... crop, byte count and cadence
```

## Decision

0385 is consumed and must not be relaunched. The next offline candidate should
keep the iPhone X logical canvas (so UIKit continues to use the 375x812 profile)
but add an explicit full-frame scale from `1125x2436` to `1080x2400`, together
with the inverse touch-coordinate transform. It should remain an opt-in,
diagnostic display change and should not alter Wi-Fi capabilities or selectors
in the same round.

