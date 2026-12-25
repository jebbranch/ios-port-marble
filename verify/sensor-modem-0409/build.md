# 0409 active SMP2P plus GLINK candidate

0409 reuses the local full XNU build with the 0408 active SMP2P layer and adds
the bounded GLINK item/FIFO preparation. The existing GLINK and QRTR codec host
tests pass, and the new GLINK source compiles with strict Clang flags. Static
image verification passed with `device_access=false`.

The frozen image is 160,538,624 bytes with SHA-256
`d0960321b875c3ece38ca0686f49001d77bc8c9ee6c861639d6cf6f1d006c333`. It uses
SMEM items 478, 479 and 480 with a 0x8000-byte TX FIFO. The boot line carries
`marblemodemactive=1`, `marblemodemglink=1` and timestamp `1798173743`.
