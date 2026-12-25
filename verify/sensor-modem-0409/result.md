# 0409 · SMP2P ready passed, GLINK items prepared but version agreement not reached

0409 reuses the verified active SMP2P handshake and adds GLINK item preparation
in the same worker. The device returned to Android after one RAM-only boot with
no host reboot command. Modem budget is **9/500**.

## Device evidence

Image SHA-256
`d0960321b875c3ece38ca0686f49001d77bc8c9ee6c861639d6cf6f1d006c333`.
ADB returned as `device` about 136 seconds after boot. HFSX postcheck passed.
The ring identity is `marbletime=1798173743`. Ring bytes advanced from the
preflight capture and raw/text byte verification passed. See
[`capture-check.json`](capture-check.json).

## Integrated result

The active SMP2P path still succeeds. Item 428 is created, `master-kernel` is
published, the MPSS doorbell succeeds, and item 435 reaches `slave-kernel=0x6`.
PAS4 INIT, MEM_SETUP, 30 loads and AUTH all pass.

GLINK preparation also returns `rc=0`. The ring reports descriptor item 478 at
`0xdf030/32`, TX FIFO item 479 at `0xdf060/16384`, no RX item 480 yet, and one
GLINK version command sent. `version=1/0` means the AP sent GLINK version 1 but
the MPSS side did not acknowledge it during this boot window. The GLINK codec
poll itself returned zero messages and no ring error. The line contains the
literal escaped newline from the initial 0409 formatter, so the marker is still
usable for the structured fields.

QRTR and QMI are not claimed. The only QRTR line is the existing codec witness
from the kernel image, which does not prove a live MPSS peer or service.

The next step is to diagnose why GLINK version acknowledgement is absent. The
most likely boundary is the MPSS GLINK edge or doorbell direction. Item 480
must appear and the RX FIFO must become available before QRTR/QMI work can be
meaningfully tested. 0409 does not need a repeat because it already proves the
combined SMP2P plus GLINK preparation path is safe and preserves PAS4 reset.
