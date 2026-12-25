# 0412 · Active IPCRTR open attempt, QRTR still pending

0412 changed only the GLINK channel direction from passive remote-open to AP
active `IPCRTR` open. PAS4, active SMP2P and GLINK version ACK remained safe and
the device returned to Android after one RAM boot. Modem budget is **12/500**.

The final marker remained `QRTR0411 started=0 services=0 glink-up=0`. Item 480
was still absent and no QRTR hello or remote service list appeared. The active
open attempt did not change the result, so the unresolved boundary is before
the channel reaches up state. SMP2P ready/handover and GLINK version 1/1 remain
verified. QRTR/QMI and `CommCenter` remain open work.
