# Wi-Fi UI + normalized touch fit · 0387 one-shot criteria

Date: 2026-12-20. Branch: `interrupt`.

## Candidate and scope

0386 enabled full-frame scaling from the iPhone X logical canvas
1125x2436 to the 1080x2400 physical panel. The operator could not test the UI
because touch was incorrect. Source review found that 0386 transformed panel
coordinates to logical pixels, but failed to normalize the resulting values
back to the HID event's 16.16 0..1 coordinate range.

0387 changes only the fit-mode touch transform:

- clamp the hardware touch sample to the physical panel as before;
- publish normalized HID coordinates as `x / 1080` and `y / 2400` in 16.16;
- leave display fitting, logical display geometry, Wi-Fi, audio, GPU and user
  client behavior unchanged.

| Item | Frozen value |
|---|---|
| Integrated baseline | 0386 / 0385 Wi-Fi user-client and framebuffer-fit source |
| New patch | `xnu/patches/0387-marble-touch-panel-normalized.patch` |
| Candidate image | `out/wifi-ui-0387-20261220/shim-xnu.img` |
| Image size / SHA-256 | 122,896,384 bytes / `0c9d25eafc4cabc206d825ab07c8c48f290b7268a9ee8bc4208d72e193920956` |
| Raw kernel SHA-256 | `6afcb7fcf5e5b4a1e46d26505184c9a47311a3c141ff4c86717b16ccab994c33` |
| CNTP-patched kernel SHA-256 | `e94f826fc75cd4b7420d15cd953fee72feb4dcfaaeae3bffd8e6e53c69abfb0f` |
| CNTP NOP offset | `0x584388`, exactly one raw `msr CNTP_CTL_EL0, x8` |
| `marbletime` | `1797741356` |
| Boot line | 588 bytes; maximum 590 |
| RAMDisk | 39 entries / 91,997,932 bytes |
| Mode | KEEPALIVE, eight CPUs, no automatic reset |
| Budget before launch | Wi-Fi 91/120; GPU 249/300 |
| Budget after one launch | Wi-Fi 92/120; GPU 250/300 |

## Device preflight and boundary

Immediate read-only preflight passed on serial `2aa26095`:

- state `recovery`, product `marble`;
- userdata partition start/size `24858624 / 470183896` sectors;
- HFSX signature `HX`, allocation block 4096 bytes, total blocks 4,194,304,
  free blocks 386,109;
- pre-ring `total=321916`, `seq=306`;
- no device writes.

The full record is in [`preflight-launch.json`](preflight-launch.json).

Exactly one RAM-only `fastboot boot` is in scope. No flash, erase, format,
partition, GPT, `persist`, `modemst`, or other storage operation. The device
must be in Recovery on serial `2aa26095`; `boot_interactive.sh` may transition
Recovery to the bootloader as part of its normal handoff. Do not retry 0387 if
the device hangs or the launch handoff fails.

## Operator observation

Before touching Wi-Fi controls, test the display/touch path:

1. tap targets at the center and near all four screen edges;
2. open and dismiss the keyboard and check both side buttons;
3. use the home/app-switch gesture to confirm edge gesture coordinates;
4. verify browser UA remains 375x812 and the top/bottom/side content is visible.

Only after that should the status icon and saved Wi-Fi connection be observed.
Do not toggle Wi-Fi or switch networks before the first observation. Report
apparent disconnect time, but do not provide credentials.

## Ring decision rules

The post-run ring must contain `marbletime=1797741356`. Require:

```text
MARBLE FB FIT: logical=1125x2436 panel=1080x2400 mode=scale
MARBLE HID FIT: normalized panel=1080x2400 logical=1125x2436
```

The normalization helper is tested at panel origin, midpoint and final pixel:
0 maps to 0; midpoint maps to 0.5 in 16.16; the final pixel remains below 1.0.
The WI-Fi user-client remains selector-unsupported and `en0 caps=0`; a hollow
icon remains within scope and must not be interpreted as a 0387 touch failure.

