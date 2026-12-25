# 0408 · Active SMP2P handshake produced MPSS ready and handover

0408 is the first integrated modem boot after the 0407 passive observation. The
candidate created the AP outbound SMP2P item before PAS4 INIT, published
`master-kernel`, sent the MPSS doorbell and then ran the existing PAS4 lifecycle.
The device returned to Android without a host reboot command. Modem budget is
now **8/500**.

## Device evidence

The image was
`out/pas-0408-active-1798172738/shim-build/shim-xnu.img` with SHA-256
`0d9e2265d770ce9eb546534a4fc4413355174c3f61635a777e87a84935c5b920`.
Sending and Booting returned `OKAY`. ADB became available as `device` 155.636
seconds after the boot command. The host issued one `fastboot boot` and zero
postboot reboot commands.

The ring identity is uniquely `marbletime=1798172738`. The pre-ring header was
`80716/16`. The captured ring is `80610/16`. The raw 4,198,400-byte region and
the decoded 80,610-byte text window match byte for byte. The Android HFSX
postcheck passed with signature `HX`, 4096-byte blocks and 4,194,304 total
blocks. See [`capture-check.json`](capture-check.json) and
[`ring-verdict.json`](ring-verdict.json).

## Active SMP2P result

The active configuration mapped SMEM read/write, TCSR mutex `0x1f43000` and
IPCC `0xed18000`. `ACTIVE0408` reports

```text
rc=0 out=0xe3070/340 in=0/0 existed=0 entry=0 ring=0
```

The kernel allocated item 428 at `0xe3070`, wrote a 340-byte SMP2P object with
`master-kernel`, and sent IPCC value `0x20002` successfully. This happened before
PAS4 INIT.

Before the active handshake, item 435 was absent. During the reset wait it first
appeared with a valid SMP2P header and zero populated entries. A later snapshot
reported two populated entries and `slave-kernel` at index 1 with value `0x6`.
The value contains the ready bit and handover bit and has no fatal bit.

The fixed 15-second window completed 151 samples. 149 samples were valid after
the two initial missing-entry snapshots. The summary still reports
`fresh=0` because the tracker requires a clear-to-set edge. For active mode, the
appearance of item 435 after the successful item-428 creation is the freshness
witness. The scorer therefore reports
`diagnostic_complete=true`, `fresh_ready=true` and
`active_smp2p_ready_observed`.

## PAS4 and scope

PAS4 INIT, MEM_SETUP, all 30 MDT loads and AUTH returned zero. ARM0406 and
RESET0406 each appeared once and the device automatically returned to Android.
The ring contains no GLINK, QRTR, QMI or CommCenter readiness marker. 0408 proves
the AP↔MPSS active SMP2P handshake and MPSS ready/handover. It does not yet prove
GLINK channel open, QRTR node discovery, QMI service availability, IPA data
plane readiness or cellular userland operation.

Private raw and decoded captures remain local at
`logs/raw/ring-modem-active-0408-local-1798172738.bin` and
`logs/raw/ring-modem-active-0408-local-1798172738.txt`.
