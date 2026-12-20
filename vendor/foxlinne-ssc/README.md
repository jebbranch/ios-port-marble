# Imported SSC wire codec

`MarbleSsc.c` and `MarbleSsc.h` are copied byte-for-byte from
`ad1095445/UniXNU_marble`, local inspected commit
`7350a6e7cfb92e0ce83a63cd8c07171e524781bb`, package path `package/`.
Their source SHA-256 values are:

- `MarbleSsc.c`: `127d07d8674fd2c002f1c683f7ce5adbaa937659730035ea04a4b69a2d809c3f`
- `MarbleSsc.h`: `1890f5c2a71900547fb5dfcea71659932f32de8dee64c27cbff545d4b648c575`

The accompanying `LICENSE` is the external repository's root license
(`BSD-2-Clause-Patent`); each source file also retains its SPDX identifier.

This is only a bounded QMI/SSC wire codec. It does not access hardware, start
SLPI, implement the SMEM/SMP2P/IPCC/GLINK/QRTR lifecycle, publish IOHID
events, or establish CoreMotion compatibility. The remote branch moved while
being inspected; this import is pinned to the exact local commit above rather
than claiming to follow a moving branch head.

Run `python3 -I tools/test_marble_ssc_protocol.py` from the project root for
strict Clang, ASan, and UBSan host coverage.
