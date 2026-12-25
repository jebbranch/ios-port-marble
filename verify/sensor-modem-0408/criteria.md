# 0408 integrated MPSS SMP2P handshake criteria

0408 is the first candidate that actively initializes the AP side of the MPSS
SMP2P link. It keeps the PAS4 lifecycle and automatic reset from 0406/0407, then
adds only the minimum outbound SMP2P handshake. GLINK is still limited to the
existing codec availability and is recorded separately. QRTR, QMI, IPA and
CommCenter are not claimed by this candidate.

## Frozen candidate

- Label `modem-active-0408-local-1798172738`
- Image `out/pas-0408-active-1798172738/shim-build/shim-xnu.img`
- SHA-256 `0d9e2265d770ce9eb546534a4fc4413355174c3f61635a777e87a84935c5b920`
- Size 160,538,624 bytes
- Boot line 322 bytes with exactly one `marblemodempas=4`,
  `marblemodemready=1`, `marblemodemactive=1`, `marbleadsp=0`,
  `marblereboot=1` and `marbletime=1798172738`
- Source kernel build SHA-256 `698661bb69a96005766e1b9fadfbf67e151e93fe7ca2fd08b9472d1998af4b00`
- Modem budget after boot **8/500**

## Required ordering

1. Preflight records Android or Recovery state, HFSX geometry and old ring header.
2. One `fastboot boot` is sent. No host reboot or power command follows it.
3. The worker maps SMEM read/write, TCSR mutex `0x1f43000` and IPCC `0xed18000`.
4. Before PAS4 INIT, it locates the AP↔MPSS partition, creates or reuses item
   428 under the mutex, writes a 340-byte SMP2P outbound object, publishes
   `master-kernel`, and sends IPCC value `0x20002`.
5. The PAS4 sequence then records INIT, MEM_SETUP, all 30 MDT loads and AUTH.
6. The worker records item 435 and samples `slave-kernel` during the existing
   15-second automatic reset wait. The summary must account for every sample.
7. The device returns to Android or Recovery without manual intervention and
   the HFSX postcheck passes.

## Handshake evidence

The unique `ACTIVE0408` line must report `rc=0`, `entry=0`, `ring=0`, a 340-byte
outbound item and IPCC `0xed18000`. The `out_existed` field distinguishes a
pre-existing item from an allocation performed by this boot. Allocation or
doorbell failure is a complete diagnostic result and does not become a ready
claim.

The ready result is classified independently.

- `fresh_ready=true` requires a valid clear baseline followed by a valid
  `slave-kernel` ready bit and `fatal=0`.
- `fatal=1` is a modem fatal result.
- item 435 missing, empty, or lacking `slave-kernel` is an incomplete or
  no-ready observation, depending on whether the snapshot sequence is complete.
- GLINK, QRTR and QMI are recorded only when their own protocol markers prove
  they ran. PAS success alone does not imply any of them.
