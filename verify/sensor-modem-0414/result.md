# 0414 · MPSS firmware running, IPCRTR open and QRTR HELLO complete

A single temporary RAM boot of 9367531 returned to Android in 137.994 s.
No host reset followed launch. Timestamp 1798189696, 81,115 decoded bytes,
raw ring and HFSX checks all match. Modem budget 14/500.

The 30 segments match the frozen MDT. PAS4 INIT, MEM_SETUP and AUTH returned
zero. The slave-kernel entry changed from absent to 0x6 with no fatal bit.
The 15-second monitor saw 149 valid samples. Both ARM and PSCI reset were logged.

Correcting SEND_ID from the page base to 0xed1800c got the peer past the first
eight bytes. The producer and consumer ended at 0xd8 for TX and 0x318 for RX.
Item 480 bound at 0xe31d8 with 16,384 bytes. GLINK counted 41 received and 14
sent messages, one VERSION, two VERSION_ACKs, two OPENs and one OPEN_ACK.
Both channel IDs are 1, both OPEN directions completed and the channel stayed up.

Node 0 exchanged HELLO and advertised two services. There were no parse errors,
send refusals or GLINK drops. This build did not log the two service IDs.
None of the three requested instance-1 services was present at the snapshot.
DMS was never sent. Mode 255 is the unavailable sentinel. No radio or SIM
conclusion follows. See [transport](transport.json), [lifecycle](ring-verdict.json)
and [capture](capture-check.json).
