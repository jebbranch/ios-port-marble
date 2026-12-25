# 0409 integrated GLINK handshake criteria

0409 carries the verified 0408 active SMP2P handshake and adds the first GLINK
SMEM preparation in the same PAS4 worker. It allocates or reuses items 478 and
479, locates item 480, initializes GLINK version 1 and polls the FIFO after
AUTH. QRTR and QMI markers are recorded if they appear, but this candidate does
not claim cellular service without their own evidence.

- image `out/pas-0409-glink-1798173743/shim-build/shim-xnu.img`
- SHA-256 `d0960321b875c3ece38ca0686f49001d77bc8c9ee6c861639d6cf6f1d006c333`
- boot line 341 bytes, timestamp `1798173743`
- modem budget after boot **9/500**

The active item 428 and MPSS ready/handover conditions from 0408 remain required.
GLINK success requires `GLINK0409 rc=0`, valid descriptor and TX FIFO sizes,
the expected item IDs, a version command sent, and a version agreement or a
separate explicit timeout result. A GLINK timeout does not erase a successful
SMP2P result. QRTR/QMI readiness requires separate protocol markers.
