# 0415 · Boot memory handoff and MPSS service directory

One RAM boot of `out/pas-0415-pd-1798191082/shim-build/shim-xnu.img`,
SHA-256 `16a1e52c189e5fcf67a0c55bffd16a9bf45a737ba05032c00d960d6ab27a0c4b`.
Local kernel and shim code 9f868b0. The RAMDisk and all 30 MDT loads match
0414. The only non-time boot line change is an empty handoff slot. Modem
budget after launch 15/500.

1. Require the new shim to validate the actual embedded Image and FDT, compare
   the selected 0x290000 bytes to their high copy, clear the released source
   and write the record. XNU must check the record before metadata writes.
   Reject an absent record or legacy fixed address. Check the logged ranges
   against the frozen segment table and actual PAS begin address.
2. Preserve 0414 firmware, SMP2P, acknowledged IPCRTR channel, node 0 HELLO,
   complete ring identity and integrity, automatic Android or Recovery return
   and HFSX checks. Require a single PSCI RESET with identity 1798191082.
3. Publish service 0x40 instance 0x101 from AP port 1 after HELLO. Require
   one advertisement sent, no queued or lost packets and no invalid requests.
   Report actual request/reply counts separately. Log up to 12 remote entries.
   Only matched QMI responses count for DMS. No radio mode change.
4. No RMTFS memory assignment, no NV or partition access by the modem service,
   no flashing. The 2.5 MiB staging range remains AP-only.
