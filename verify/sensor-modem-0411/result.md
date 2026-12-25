# 0411 · QRTR channel pending on missing GLINK RX FIFO

0411 combines the verified PAS4, active SMP2P and GLINK version retry path with
an `IPCRTR` channel callback that would start QRTR after GLINK channel-up. The
device returned to Android after one RAM-only boot and all previous lifecycle
checks passed. Modem budget is **11/500**.

The ring proves `GLINK0410 retry=1 version=1/1`, so MPSS acknowledged GLINK
version 1. The final QRTR marker is

```text
MARBLE MODEM QRTR0411: started=0 services=0 glink-up=0
```

Item 480 was still absent, so the `IPCRTR` channel never reached up state and
QRTR hello/service discovery did not run. This is a bounded transport result,
not a QMI or CommCenter failure. The next step is to investigate the MPSS RX
FIFO publication and channel-open direction while preserving the already
verified SMP2P and GLINK version chain.
