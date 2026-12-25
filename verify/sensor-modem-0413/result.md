# 0413 · RX connected, IPCRTR OPEN_ACK pending

One RAM boot of the frozen image returned to Android in 138 s. Both fastboot
steps succeeded, with no subsequent host reset. The 30 PAS4 loads, AUTH,
slave-kernel 0x6, reset, HFSX and byte-for-byte ring checks passed. Budget 13/500.

The final GLINK0413 record reads `rx-data=1 txh=0x30 txt=0x8 rxh=0x40 rxt=0x40
msgs=4/5 chan=0/1`. The format reports RX then TX. RX was mapped and consumed
four messages. Of five sends only the first eight bytes advanced through the
peer's tail. The peer opened IPCRTR, but our OPEN lacked an acknowledgement.
There was no QRTR session.

The older GLINK0410 offset stayed at its prepare-time value after late binding.
It cannot establish absence of item 480 in 0410–0412. The codec sets
version_agreed on either VERSION or VERSION_ACK. The old retry flag copied
agreement and cannot by itself prove a received ACK. The IPCC callback wrote
offset zero, while the existing marble GLINK driver uses SEND_ID at +0x0c.
The next test should check real peer progress with that register.
