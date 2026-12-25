# 0415 · Runtime low-PA handoff, MPSS authentication and service directory

One `fastboot boot` of the frozen image returned to Android without a host-issued reset in 142.062 seconds. The postcheck found HFSX with the expected geometry. The 81,610-byte decoded ring matches the captured raw ring byte-for-byte, and the identity is `marbletime=1798191082`. The modem boot budget is 15/500.

## Memory and PAS4

The new shim validated its embedded ARM64 Image and live FDT, copied and compared the candidate low region against the high-memory segment, cleared the released source and published the handoff record. XNU accepted the record before writing PAS metadata. The log records metadata PA `0xa8e10000`, allocation extent `0xa8e10000..0xa90a0000`, and source segment `0xa8e01410..0xa96bd410` with its high copy at `0x8412ec000`. PAS4 INIT, MEM_SETUP, all 30 MDT segments, and AUTH_AND_RESET returned success. `slave-kernel` reached value `0x6` with ready and handover bits set and no fatal bit.

This establishes the AP-side runtime source handoff and successful PAS lifecycle. The kernel did not perform an SCM memory assignment of the separate 2.5 MiB RMTFS staging area.

## GLINK and QRTR

The AP and MPSS exchanged QRTR HELLO on node 0. GLINK stayed up with acknowledged open, both FIFO indices drained to equal head/tail, and no corrupt-stream or dropped-message marker. The AP advertised SERVREG_LOC service `0x40:0x101` on local port 1. The service-directory handler accepted two requests and queued two replies. There were no invalid requests, full or pending TX entries.

The MPSS announced two services:

| Service ID | Instance | Node | Port | Name |
|---:|---:|---:|---:|---|
| `0x42` | `0xb401` | 0 | 2 | SERVREG_NOTIF |
| `0x2b` | `0x1202` | 0 | 1 | SSCTL/SYSMON |

The ring had no DMS (`2`), UIM (`11`) or NAS (`3`) service at this checkpoint. No DMS request was sent. Radio registration, SIM state, data service and `CommCenter` are still unverified.

Evidence is in [the frozen criteria](criteria.md), [static preflight](static-preflight.json), [device precheck](device-before.json), [device postcheck](device-after.json), [ring verdict](ring-verdict.json), [capture check](capture-check.json) and [protocol summary](transport.json).
