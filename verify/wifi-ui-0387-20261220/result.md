# Wi-Fi UI + normalized touch fit · 0387 launch handoff

Date: 2026-12-20. Branch: `interrupt`.

The frozen 0387 candidate was launched once from Recovery using:

```text
SERIAL=2aa26095 bash scripts/boot_interactive.sh out/wifi-ui-0387-20261220/shim-xnu.img
```

The script transitioned Recovery to the bootloader and issued one RAM-only
`fastboot boot`. Sending and Booting both returned `OKAY`; total handoff time
was 2.951 seconds. No flash, erase, format, partition, GPT, `persist`, or
modem-storage operation was issued.

The operator test is now in progress. Test taps at the center and near all four
edges, the keyboard's left/right buttons, and the home/app-switch gesture.
Return the device to Recovery before the ring is collected. The post-run ring
is admissible only with `marbletime=1797741356`.

Frozen criteria: [`criteria.md`](criteria.md). Build and static verification:
[`build.md`](build.md) and [`static-preflight.json`](static-preflight.json).
No test outcome or post-run ring has been recorded yet.

