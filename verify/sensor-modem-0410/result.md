# 0410 · GLINK version retry acknowledged by MPSS

0410 kept the 0409 integrated PAS4, active SMP2P and GLINK item preparation.
After AUTH, it performed one bounded GLINK version retry when the initial
version had no acknowledgement. The device returned to Android after one RAM
boot with no host reboot command. Modem budget is **10/500**.

The image and ring identity were `marbletime=1798174511`. PAS4 INIT,
MEM_SETUP, 30 loads, AUTH and active SMP2P `slave-kernel=0x6` remained present.
The decisive new marker is

```text
MARBLE MODEM GLINK0410: retry=1 version=1/1 poll=0 ring=0 rx=0/0
```

`version=1/1` proves MPSS acknowledged GLINK version 1 after the retry. Item
480 was still absent at the final summary and no GLINK channel open or QRTR/QMI
service marker appeared. This is a successful GLINK version handshake, with
channel and QRTR discovery still pending.
