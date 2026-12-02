# Wi-Fi MSI fallback / boot76 — result

Date: 2026-12-02 (Asia/Taipei)
Frozen criteria: [`criteria.md`](criteria.md), commit `2a21f24`
Attempt: one `fastboot boot`; total budget **76/120** after the attempt.

## Outcome

The candidate did **not** reach the Wi-Fi MSI stage. The user reported the panic
`unexpected SIGKILL of launchd with reason -- namespace 9 code 0xe`, then
rebooted the device. This is an XNU panic: the built XNU's `kern_sig.c` panics
when PID 1 (`initproc`, named `launchd`) receives `SIGKILL` with a reason.

The most likely direct cause is a boot-argument typo in the tested image. Its
actual embedded cmdline (read back from the image) contains
`unentitled_ios_simulator=1`; the XNU tunable is
`unentitled_ios_sim_launch=1`. The kernel was built as
`DEVELOPMENT_ARM64_SWEET` with `XNU_TARGET_OS_OSX`. In this configuration,
`kern_exec.c` rejects an iOS binary with `OS_REASON_EXEC / WRONG_PLATFORM`
when the spawn platform is absent and neither the entitlement nor the correctly
named boot-arg bypass is active. `reason.h` maps namespace 9 to `OS_REASON_EXEC`
and code 14 (`0xe`) to `EXEC_EXIT_REASON_WRONG_PLATFORM`. A separate branch can
produce the same reason for an explicitly wrong spawn platform; no full panic
report was retained to distinguish that branch, but the missing/typoed bypass
is confirmed in the image and is sufficient to explain this launch failure.

The phrase `handshake structure not initialized` is not evidence of the exec
failure's cause. A previous project record locates that diagnostic at
`out_shmem.c:499`, where KDP reports its crash-log shared slot was not
initialized. This run has no screenshot or complete panic report to establish
exactly how that phrase appeared alongside the panic.

## Device evidence

- Candidate sent:
  `/Volumes/数据盘/marble-wifi-20261201.zooEQTtT/wifi-msi-candidate-20261202/wifi-0303-msi-20261202.img`
- Candidate SHA-256: `50a4f0b319b3ef9b0fccf45d552d889e613351b4d1178b10b158ee4d18dfadc1`.
- Boot console capture: [`../../logs/boot-wifi-msi-boot76-20261202.log`](../../logs/boot-wifi-msi-boot76-20261202.log).
- Pulled raw SWEETLOG: [`../../logs/raw/ring-wifi-boot76-20261202.bin`](../../logs/raw/ring-wifi-boot76-20261202.bin), 4,198,400 bytes, SHA-256 `614f1e654a276e14171f764b6089567be099ce1e60d59aeae0011911ca678938`.
- Decoded window: [`../../logs/ring-wifi-boot76-20261202.txt`](../../logs/ring-wifi-boot76-20261202.txt), 11,470 bytes; SWEETLOG `total=11470`, `seq=2`.
- No `sweettime=1796182798` in the ring; only `wifi runtime v1 embedded=1 admitted=1` and `phase2 milestone=1` were present. There is no `msi-cap`, PCIe stage 3, SMMU setup, or BHI/BHIE transfer witness. Identity gate failed; the ring cannot score any Wi-Fi/MSI result.
- No retry, flash, GPU probe, or persistent partition write was performed. User reports the device has rebooted.

## Decision / next step

Boot76 criteria remain unchanged. Do not reuse this candidate or reboot
automatically. The corrected next candidate was repackaged by
`tools/build_wifi_msi_image.py`; it asserts the exact
`unentitled_ios_sim_launch=1` key and rejects the misspelled alias. Its image
and boot77 criteria are recorded in
[`../wifi-msi-boot77-plan/criteria.md`](../wifi-msi-boot77-plan/criteria.md).
The host currently sees no attached ADB/fastboot device, so no fresh identity,
storage, or ring preflight and no boot77 attempt has occurred. MSI fallback,
SMMU/DMA, firmware transfer, and Wi-Fi availability remain untested.
