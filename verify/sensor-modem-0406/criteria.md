# 0406 · Standalone reset after PAS4 with ADSP disabled

**Offline candidate only.** Stop before device testing. Modem budget is 5/500.
If separately authorized, this candidate uses one RAM-only boot. Do not repeat
a failed run without analyzing the ring. Use the existing read-only HFSX and
ring preflight immediately before any future boot.

The single change under test is the reset path. Use the same ADT, firmware
blob, PAS4 sequence and boot selectors as [0405](../sensor-modem-0405/criteria.md).
The new identity is `marbletime=1798008600`. Require `marblemodempas=4`,
`marbleadsp=0`, `marblereboot=1`, `ufslogsecs=1` exactly once, the default
ring and no exclusive `marblepasq` selector.

## Before a boot

- Match the exact CI run, commit, iOS profile, successful gates and SHA-256.
  Require clean patch replay, the sanitized host dispatch and lifecycle tests,
  and the static verifier with `--lifecycle --worker-reset`. Both new format
  strings must appear once in the kernel and once in the Android image.
- Verify one CNTP_CTL change, matching payload and boot image, and compare
  all 30 MDT segments to 0405. Confirm the private RAMDisk is unchanged.
- The UFS PAS call is synchronous. The worker runs only once it returns.
  This addresses the skipped GLINK tail. It cannot reset a device stuck
  inside PAS or before worker startup. The 15-second delay starts at ARM,
  not at fastboot or power-on. Recovery is observed separately from PSCI.

## Device verdict

1. Require an unambiguous matching identity and no XPU, abort, SMMU fault
   or panic. No old or mixed ring is admissible.
2. Require one ordered PAS4 begin, successful INIT, successful MEM_SETUP,
   all 30 matching LOAD records, successful AUTH and the 0405 acceptance
   marker. Success means `ret=0 r1=0` for each SCM operation. Report r2.
   If an operation fails after successful INIT, require one successful
   FAILSHUT before arming. Cleanup alone cannot pass the lifecycle.
3. After the PAS outcome require exactly one of each, in order.

   ```text
   MARBLE MODEM ARM0406: pas=4 adsp=0 reboot=1 marbletime=1798008600 wait_ms=15000
   MARBLE MODEM RESET0406: PSCI SYSTEM_RESET marbletime=1798008600
   ```

   Reject any second PSCI reset. Concurrent ordinary log lines can follow
   RESET while the worker syncs and yields to the log writer for 100 ms.
4. Require an **unaided** return to Recovery and a successful HFSX and ring
   postcheck. A manual restart fails the automatic return requirement even
   with a complete ring. Record the observed ADB state separately.
5. No modemst/persist operation, NV, live RMTFS or radio test. The metadata
   address `0xf5000000` still lacks ABL-to-XNU ownership proof. These markers
   do not measure MPSS ready, sustained execution or cellular service.
