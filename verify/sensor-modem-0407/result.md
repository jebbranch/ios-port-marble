# 0407 · PAS4 lifecycle passed, fresh SMP2P ready not observed

0407 is a valid single RAM-only boot under the frozen criteria. The device
accepted PAS4 INIT, MEM_SETUP, all 30 MDT load segments and AUTH. The worker
recorded one ARM0406 marker and one RESET0406 marker, then the device returned
to Recovery without a host reboot command. The modem budget is now **7/500**.

## Device evidence

The local image was
`out/pas-0407-ready-1798110222/shim-build/shim-xnu.img` with SHA-256
`138ce5e727a095276927944d7f43c08494ada93f07923741d527dbe4a101e31f`.
Sending and Booting both returned `OKAY`. ADB was unavailable after boot and
returned as `recovery` 82.809 seconds after the boot command. The host issued
one `fastboot boot` and zero postboot reboot commands.

The only ring identity is `marbletime=1798110222`. The pre-ring header was
`total=79267/seq=15`. The captured ring is `total=80716/seq=16`. The raw
4,198,400-byte region and the decoded 80,716-byte text window match byte for
byte. The Recovery HFSX postcheck passed with signature `HX`, 4096-byte blocks,
4,194,304 total blocks and 404,952 free blocks. See
[`capture-check.json`](capture-check.json) and
[`ring-verdict.json`](ring-verdict.json).

## PAS4 and reset result

INIT, MEM_SETUP and AUTH all returned zero. The 30 load records match the
static MDT table. No FAILSHUT, duplicate reset, XPU, abort, SMMU fault or
kernel panic was found in the scored lifecycle window. `ring-verdict.json`
reports `lifecycle.passed=true`, `automatic_reset=true` and
`postcheck_passed=true`.

## SMP2P result

The read-only observation configuration was accepted with `map_rc=0`, SMEM
base `0x80900000`, size `0x200000`, remote PID 1 and item 435. The first three
snapshots found the AP↔MPSS partition at `0xdf000/0x7c000`, but item 435 was
absent and therefore returned `rc=-7` (`MARBLE_SMEM_MISSING`). During the reset
window, item 435 appeared at `0xe70b0` with 340 bytes and a valid SMP2P header.
Its counts word was `0x10`, meaning zero populated entries out of 16. The
`slave-kernel` entry was absent, so the snapshot returned `rc=-24` and no value.

The 15-second window completed all 151 samples at 100 ms intervals. The summary
was `samples=151 valid=0 clear=0 fresh=0 fatal=0 auth=1`. The frozen scorer
therefore reports `passed=true`, `diagnostic_complete=true`,
`fresh_ready=false` and outcome `no_valid_smp2p_observation`.

This result does not prove that MPSS rejected the ready state. The current
candidate deliberately performed only a read-only observation. The reference
modem path allocates the AP outbound SMP2P item 428, publishes `master-kernel`,
registers the MPSS IPCC callback and rings the SMP2P signal before servicing
the inbound item. 0407 performed none of those active handshake steps. The
next engineering step is to validate that handshake offline and design a
separate bounded candidate that makes the minimum required outbound item/IPCC
actions, with new markers and its own preflight. No second boot is implied by
this result.

Private raw and decoded captures remain local at
`logs/raw/ring-modem-ready-0407-local-1798110222.bin` and
`logs/ring-modem-ready-0407-local-1798110222.txt`.
